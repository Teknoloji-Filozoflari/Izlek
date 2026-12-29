/**
 * What the screens talk to: settings, TMDb, backups and the user's server.
 *
 * Knows nothing about React or Android, so tests can run it. Personal data is
 * changed only through `edit`, which also plans the next synchronisation.
 */

import { backupText, importBackup, readBackup, summaryOf, type Summary } from "../core/backup.ts";
import {
  BackupFailedError, MassDeletionError, openConflicts, SyncBusyError, SyncEngine, syncState, waitingCount,
} from "../core/engine.ts";
import { AwardsCatalog, findCard, Watched, type RawRecord, type Snapshot } from "../core/awards.ts";
import { due, isFresh, prune, putCard, putMeta } from "../core/fill.ts";
import { localDay, type Obj } from "../core/json.ts";
import { IncompleteError, setSeason, setStatus, splitMedia } from "../core/library.ts";
import { metaOf, type Card, type Detail, type Person } from "../core/meta.ts";
import type { Status, Title } from "../core/records.ts";
import { ServerClient, ServerError, type Device, type ErrorCode } from "../core/server.ts";
import type { Store, Tx } from "../core/store.ts";
import { Tmdb, TmdbError, type Filters, type Found, type Role, type TmdbCode } from "../core/tmdb.ts";
import { CancelledError, fetchSnapshot, sparqlOver, WikidataError } from "../core/wikidata.ts";

export interface Secrets {
  get(name: "tmdb" | "server"): Promise<string | null>;
  set(name: "tmdb" | "server", value: string | null): Promise<void>;
}

export interface Copy {
  name: string;
  /** As in the file name: `2026-12-22T10-15-00`. */
  made: string;
}

/** Private files of the app, one per backup. */
export interface Copies {
  list(): Copy[];
  read(name: string): Promise<string>;
  write(name: string, text: string): void;
  remove(name: string): void;
}

export interface Settings extends Obj {
  language: string;
  theme: "system" | "dark" | "light";
  days: number;
  includePlanned: boolean;
  /** Colours, frames and background; `ui/appearance.ts` checks it. */
  look: Obj | null;
  /** File name of the user's own background. */
  photo: string | null;
}

export type Theme = Settings["theme"];
export type ServerProblem = ErrorCode | "backup" | "local";
export type Deletion = { count: number; total: number; onServer: boolean };
export type Notice = { key: string; values?: { [name: string]: string | number }; at: number };

export interface AppStatus {
  /** False until the Keystore has been read. */
  ready: boolean;
  token: "none" | "ok" | "refused";
  fill: { done: number; total: number } | null;
  offline: boolean;
  /** Step of the running download, else what the last one ended with. */
  awards: { step: number; message: string };
  server: {
    address: string | null;
    busy: boolean;
    needsPassword: boolean;
    problem: ServerProblem | null;
    deletion: Deletion | null;
  };
  notice: Notice | null;
}

const EDIT_MS = 5_000;
const EVERY_MS = 300_000;
const RETRY_MS = [60_000, 120_000, 240_000, 480_000, 900_000];
const FOREGROUND_MS = 30_000;
const KEEP_COPIES = 5;
const AT_ONCE = 3;

const DEFAULT_SETTINGS: Settings = { language: "", theme: "system", days: 30, includePlanned: false, look: null, photo: null };

export interface Parts {
  store: Store;
  secrets: Secrets;
  copies: Copies;
  version: string;
  deviceName: string;
  region: string;
  /** TMDb's code for the chosen language, such as `tr-TR`. */
  tmdbLanguage: () => string;
  /** The award data that came with the app. */
  awards: () => Snapshot;
}

export class Session {
  readonly store: Store;
  readonly version: string;
  status: AppStatus = {
    ready: false, token: "none", fill: null, offline: false, notice: null, awards: { step: 0, message: "" },
    server: { address: null, busy: false, needsPassword: false, problem: null, deletion: null },
  };
  private readonly parts: Parts;
  private readonly listeners = new Set<() => void>();
  private revision = 0;
  private token: string | null = null;
  private client: ServerClient | null = null;
  private engine: SyncEngine | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private wakeAt = Infinity;
  private failures = 0;
  private lastTry = 0;
  /** When the server last answered something other than a synchronisation. */
  private reachedAt = 0;
  private dirty = false;
  private filling = false;
  /** Titles TMDb does not know; asked again only after a restart. */
  private readonly unknown = new Set<string>();
  private catalog: AwardsCatalog | null = null;
  private download: AbortController | null = null;
  private readonly loading = new Map<string, Promise<void>>();
  private readonly prepared: Promise<void>;

  constructor(parts: Parts) {
    this.parts = parts;
    this.store = parts.store;
    this.version = parts.version;
    this.store.subscribe(() => this.tell());
    this.prepared = this.load();
  }

  // Watching ------------------------------------------------------------------

  readonly subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  readonly snapshot = (): number => this.revision;

  private tell(): void {
    this.revision += 1;
    for (const listener of [...this.listeners]) listener();
  }

  private change(part: Partial<AppStatus>): void {
    this.status = { ...this.status, ...part };
    this.tell();
  }

  private changeServer(part: Partial<AppStatus["server"]>): void {
    this.change({ server: { ...this.status.server, ...part } });
  }

  notify(key: string, values?: Notice["values"]): void {
    this.change({ notice: { key, at: Date.now(), ...(values ? { values } : {}) } });
  }

  dismissNotice(): void {
    if (this.status.notice) this.change({ notice: null });
  }

  // Starting ------------------------------------------------------------------

  private async load(): Promise<void> {
    prune(this.store);
    try {
      this.token = await this.parts.secrets.get("tmdb");
      const saved = await this.parts.secrets.get("server");
      if (saved) {
        const { address, token } = JSON.parse(saved) as { address: string; token: string };
        this.open(address, token);
        this.changeServer({ address });
      }
    } catch {
      // A new phone or lock screen can make old keys unreadable; both are asked
      // for again and no personal data depends on them.
      this.notify("phone.keys_unreadable");
    }
    this.change({ ready: true, token: this.token ? "ok" : "none" });
  }

  /** Called at start and whenever the app comes to the front. */
  async foreground(): Promise<void> {
    await this.prepared;
    if (this.engine && Date.now() - this.lastTry >= FOREGROUND_MS) this.plan(0);
    void this.fill();
  }

  /** Send what was just changed before Android puts the app to sleep. */
  async background(): Promise<void> {
    await this.prepared;
    if (this.dirty) await this.sync();
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.wakeAt = Infinity;
  }

  // Settings ------------------------------------------------------------------

  get settings(): Settings {
    return { ...DEFAULT_SETTINGS, ...this.store.get<Settings>("setting", "app") };
  }

  setSettings(part: Partial<Settings>): void {
    this.store.write((tx) => tx.set("setting", "app", { ...this.settings, ...part } as Obj));
  }

  // Personal data -------------------------------------------------------------

  edit<R>(work: (tx: Tx) => R): R | undefined {
    let result: R;
    try {
      const before = this.store.version;
      result = this.store.write(work);
      if (this.store.version === before) return result;
    } catch (error) {
      if (error instanceof IncompleteError) throw error;
      this.notify("phone.not_saved");
      return undefined;
    }
    this.dirty = true;
    if (this.engine && !this.status.server.deletion) this.plan(EDIT_MS);
    void this.fill();
    return result;
  }

  add(card: Card, status: Status): void {
    this.edit((tx) => {
      putCard(tx, card);
      setStatus(tx, `${card.kind}:${card.id}`, status);
    });
  }

  /** Mark a season or a whole show, reading its missing episodes first. */
  async markSeason(show: number, season: number | null, watched: boolean): Promise<void> {
    const work = (tx: Tx) => setSeason(tx, show, season, watched);
    try {
      this.edit(work);
    } catch {
      try {
        await this.refresh(`tv:${show}`, true);
        this.edit(work);
      } catch {
        this.notify("phone.episodes_missing");
      }
    }
  }

  // TMDb ----------------------------------------------------------------------

  private tmdb(token = this.token): Tmdb | null {
    return token ? new Tmdb(token, this.parts.tmdbLanguage(), this.parts.region) : null;
  }

  /** Returns the problem, or `null` when the token works and was saved. */
  async setToken(typed: string): Promise<TmdbCode | "keystore" | null> {
    const token = typed.trim();
    // Anything else could not even be sent as a header.
    if (!/^[\x21-\x7e]+$/.test(token)) return "token";
    try {
      await this.tmdb(token)?.check();
    } catch (error) {
      return error instanceof TmdbError ? error.code : "failed";
    }
    try {
      await this.parts.secrets.set("tmdb", token);
    } catch {
      return "keystore";
    }
    this.token = token;
    this.change({ token: "ok", offline: false });
    void this.fill();
    return null;
  }

  private tmdbFailed(error: unknown): TmdbCode {
    const code = error instanceof TmdbError ? error.code : "failed";
    if (code === "token" && this.status.token !== "refused") this.change({ token: "refused" });
    if (code === "network" && !this.status.offline) this.change({ offline: true });
    return code;
  }

  search(kind: Card["kind"], words: string, page: number): Promise<Found | TmdbCode> {
    return this.ask((tmdb) => tmdb.search(kind, words, page));
  }

  discover(kind: Card["kind"], filters: Filters, page: number): Promise<Found | TmdbCode> {
    return this.ask((tmdb) => tmdb.discover(kind, filters, page));
  }

  people(words: string, role: Role): Promise<Person[] | TmdbCode> {
    return this.ask((tmdb) => tmdb.people(words, role));
  }

  works(person: number, kind: Card["kind"], role: Role): Promise<Card[] | TmdbCode> {
    return this.ask((tmdb) => tmdb.works(person, kind, role));
  }

  private async ask<T>(work: (tmdb: Tmdb) => Promise<T>): Promise<T | TmdbCode> {
    const tmdb = this.tmdb();
    if (!tmdb) return "token";
    try {
      const found = await work(tmdb);
      if (this.status.offline) this.change({ offline: false });
      return found;
    } catch (error) {
      return this.tmdbFailed(error);
    }
  }

  /** Read one title from TMDb; without `force` only when it is a day old. */
  async refresh(media: string, force = false): Promise<void> {
    const saved = this.store.get<Detail & Obj>("detail", media);
    const fresh = isFresh(metaOf(this.store, media)) && saved?.language === this.parts.tmdbLanguage();
    if (fresh && !force) return;
    await this.read(media);
  }

  private read(media: string): Promise<void> {
    const running = this.loading.get(media);
    if (running) return running;
    const work = (async () => {
      const tmdb = this.tmdb();
      if (!tmdb) throw new TmdbError("token");
      const { kind, id } = splitMedia(media);
      try {
        const { meta, detail } = await tmdb.title(kind, id);
        this.store.write((tx) => putMeta(tx, media, meta, detail));
        if (this.status.offline) this.change({ offline: false });
      } catch (error) {
        this.tmdbFailed(error);
        throw error;
      }
    })().finally(() => this.loading.delete(media));
    this.loading.set(media, work);
    return work;
  }

  /** Bring names, posters and episode lists of the library up to date. */
  async fill(): Promise<void> {
    if (this.filling || !this.token || this.status.token !== "ok") return;
    this.filling = true;
    try {
      for (;;) {
        const queue = due(this.store).filter((media) => !this.unknown.has(media));
        if (!queue.length) return;
        const total = queue.length;
        let [done, stop] = [0, false];
        const worker = async () => {
          for (let media = queue.shift(); media && !stop; media = queue.shift()) {
            try {
              await this.read(media);
            } catch (error) {
              const code = error instanceof TmdbError ? error.code : "failed";
              if (code === "missing" || code === "failed") this.unknown.add(media);
              else stop = true;
            }
            done += 1;
            if (total > 1) this.change({ fill: { done, total } });
          }
        };
        await Promise.all(Array.from({ length: Math.min(AT_ONCE, total) }, worker));
        if (stop) return;
      }
    } finally {
      this.filling = false;
      if (this.status.fill) this.change({ fill: null });
    }
  }

  // Awards --------------------------------------------------------------------

  /** Downloaded data, unless the app came with something newer. */
  awards(): AwardsCatalog {
    if (this.catalog) return this.catalog;
    const own = this.parts.awards();
    try {
      const saved = this.store.get<Snapshot & Obj>("awards", "snapshot");
      if (saved && (saved.generated ?? "") >= (own.generated ?? "")) return (this.catalog = new AwardsCatalog(saved));
    } catch {
      // Unreadable data is replaced by the next download.
    }
    return (this.catalog = new AwardsCatalog(own));
  }

  watched(): Watched {
    const watched = new Watched();
    for (const [key, title] of this.store.entries<Title>("record")) {
      if (!key.startsWith("title:") || title.status !== "WATCHED") continue;
      const media = key.slice("title:".length);
      const { kind, id } = splitMedia(media);
      const meta = metaOf(this.store, media);
      watched.add(kind, id, meta?.title ?? "", meta?.localTitle ?? "");
    }
    return watched;
  }

  /** The TMDb title of an award record, or the text of what went wrong. */
  async awardCard(record: RawRecord): Promise<Card | string> {
    if (record.tmdb_id) {
      const { title, media, tmdb_id: id } = record;
      return { id, kind: media, title: title.original || title.en || "", poster: null, year: "", vote: 0 };
    }
    if (!this.token) return "awards.no_token";
    const found = await this.ask((tmdb) => findCard(record, async (words) => (await tmdb.search(record.media, words)).cards));
    if (found === null) return "awards.not_found";
    return typeof found === "string" ? (found === "token" ? "phone.token_refused" : "errors.network") : found;
  }

  async updateAwards(wait?: () => Promise<void>): Promise<void> {
    if (this.download) return;
    const stop = (this.download = new AbortController());
    const step = (number: number) => this.change({ awards: { step: number, message: "" } });
    let message = "";
    try {
      const snapshot = await fetchSnapshot(this.parts.awards(), sparqlOver(stop.signal, wait), localDay(), step, wait);
      if (stop.signal.aborted) throw new CancelledError();
      const catalog = new AwardsCatalog(snapshot);
      this.store.write((tx) => tx.set("awards", "snapshot", snapshot as unknown as Obj));
      this.catalog = catalog;
    } catch (error) {
      message = error instanceof CancelledError ? "awards.update.cancelled"
        : error instanceof WikidataError ? "awards.update.failed_network" : "awards.update.failed_data";
    } finally {
      this.download = null;
      this.change({ awards: { step: 0, message } });
    }
  }

  stopAwards(): void {
    this.download?.abort();
  }

  // Backups -------------------------------------------------------------------

  exportText(): string {
    return backupText(this.store, this.version);
  }

  /** Copy the library into the app's own folder and keep the newest few. */
  copyLibrary(): void {
    if (!this.store.entries("record").length) return;
    const made = new Date().toISOString().slice(0, 19).replace(/:/g, "-");
    this.parts.copies.write(`izlek-yedek-${made}.json`, this.exportText());
    const old = this.copies().slice(KEEP_COPIES);
    for (const copy of old) this.parts.copies.remove(copy.name);
  }

  copies(): Copy[] {
    return this.parts.copies.list().sort((a, b) => (a.made < b.made ? 1 : -1));
  }

  readCopy(name: string): Promise<string> {
    return this.parts.copies.read(name);
  }

  inspect(text: string): { document: Obj; summary: Summary } {
    const document = readBackup(text);
    // A trial run finds every problem before the user is asked.
    const nothing = Symbol();
    try {
      this.store.write((tx) => {
        importBackup(tx, document, this.parts.region);
        throw nothing;
      });
    } catch (error) {
      if (error !== nothing) throw error;
    }
    return { document, summary: summaryOf(document) };
  }

  restore(document: Obj): boolean {
    try {
      this.copyLibrary();
    } catch {
      this.notify("phone.copy_failed");
      return false;
    }
    let done = false;
    this.edit((tx) => {
      importBackup(tx, document, this.parts.region);
      done = true;
    });
    return done;
  }

  // Server --------------------------------------------------------------------

  private open(address: string, token: string): void {
    this.client = new ServerClient(address, token);
    this.engine = new SyncEngine(this.store, this.client, async () => this.copyLibrary());
  }

  private plan(delay: number): void {
    const at = Date.now() + delay;
    if (at >= this.wakeAt && this.timer) return;
    if (this.timer) clearTimeout(this.timer);
    this.wakeAt = at;
    this.timer = setTimeout(() => {
      this.timer = null;
      this.wakeAt = Infinity;
      void this.sync();
    }, delay);
  }

  /** Link this phone; the password is used once and never stored. */
  async connect(address: string, password: string): Promise<boolean> {
    if (this.status.server.busy) return false;
    const first = this.engine === null;
    this.changeServer({ busy: true, problem: null });
    try {
      const client = new ServerClient(address);
      const token = await client.connect(password, this.parts.deviceName);
      await this.parts.secrets.set("server", JSON.stringify({ address: client.address, token }));
      this.open(client.address, token);
      this.changeServer({ address: client.address, needsPassword: false, busy: false });
    } catch (error) {
      this.changeServer({ busy: false, problem: error instanceof ServerError ? error.code : "local" });
      return false;
    }
    await this.sync();
    if (first && this.status.server.problem === "backup") {
      // Without a copy nothing may be joined, so this link is given up.
      await this.unlink();
      this.changeServer({ problem: "backup" });
      return false;
    }
    return true;
  }

  async sync(allowMassDelete = false): Promise<void> {
    const { server } = this.status;
    if (!this.engine || server.busy || server.needsPassword || (server.deletion && !allowMassDelete)) return;
    this.changeServer({ busy: true });
    this.lastTry = Date.now();
    this.dirty = false;
    let next: number | null;
    try {
      const report = await this.engine.sync(allowMassDelete);
      this.failures = 0;
      this.changeServer({ busy: false, problem: null, deletion: null });
      next = this.dirty ? EDIT_MS : report.finished ? EVERY_MS : 1_000;
      if (report.received) void this.fill();
    } catch (error) {
      this.dirty = true;
      next = this.syncFailed(error);
    }
    if (next !== null) this.plan(next);
  }

  /** Returns when to try again, or `null` when the user has to act first. */
  private syncFailed(error: unknown): number | null {
    if (error instanceof SyncBusyError) return EDIT_MS;
    if (error instanceof MassDeletionError) {
      const { count, total, onServer } = error;
      this.changeServer({ busy: false, problem: null, deletion: { count, total, onServer } });
      return null;
    }
    const problem: ServerProblem = error instanceof ServerError
      ? error.code
      : error instanceof BackupFailedError ? "backup" : "local";
    const signedOut = problem === "signed_out";
    this.changeServer({ busy: false, problem, needsPassword: signedOut });
    if (signedOut) return null;
    if (problem === "unreachable" && this.reachedAt > this.lastTry) return EDIT_MS;
    const delay = RETRY_MS[Math.min(this.failures, RETRY_MS.length - 1)] ?? EVERY_MS;
    this.failures += 1;
    return delay;
  }

  /** Changes the server has not seen; only worth asking while offline. */
  waiting(): number {
    return this.engine ? waitingCount(this.store) : 0;
  }

  conflicts() {
    return openConflicts(this.store);
  }

  lastSync(): string | null {
    return syncState(this.store).last_success_at;
  }

  async devices(): Promise<Device[]> {
    const found = (await this.client?.devices()) ?? [];
    this.reachedAt = Date.now();
    // It is back; the next attempt may still be minutes away.
    if (this.status.server.problem) this.plan(1_000);
    return found;
  }

  async removeDevice(id: string): Promise<void> {
    await this.client?.removeDevice(id);
  }

  /** Stop synchronising; records stay here and on the server. */
  async disconnect(): Promise<void> {
    if (this.status.server.busy) return;
    this.changeServer({ busy: true });
    try {
      const own = (await this.devices()).find((device) => device.current);
      if (own) await this.removeDevice(own.id);
    } catch {
      // The server may be gone for good; this phone still lets go of it.
    }
    await this.unlink();
  }

  private async unlink(): Promise<void> {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.wakeAt = Infinity;
    await this.parts.secrets.set("server", null).catch(() => undefined);
    this.engine?.disconnect();
    this.engine = null;
    this.client = null;
    this.failures = 0;
    this.changeServer({ address: null, busy: false, needsPassword: false, problem: null, deletion: null });
  }
}
