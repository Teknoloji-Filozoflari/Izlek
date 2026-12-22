/**
 * Synchronise this phone's library with one server library.
 *
 * The same steps as `src/izlek/sync/engine.py`: each round pulls and merges
 * first, then sends what still differs from the last agreed state. Every write
 * is one transaction without waiting inside it, so an edit made while a request
 * is on its way is read again before anything is stored.
 */

import { isObj, same, timestamp, type Json, type Obj } from "./json.ts";
import { DEFAULTS, isDefault, merge } from "./merge.ts";
import { kindOf, length, NAME_LIMIT, putRecord, tidyOrders, titleOf, validate } from "./records.ts";
import { MAX_CHANGES, type Change, type RemoteRecord, type Transport } from "./server.ts";
import { refreshStatus } from "./shows.ts";
import type { Reader, Store, Tx } from "./store.ts";

const MAX_ROUNDS = 5;
const MASS_DELETE_COUNT = 20;
const MASS_DELETE_SHARE = 0.25;

type Base = { value: Obj | null; version: number };
type State = { library_id: string | null; cursor: number; last_success_at: string | null };

export class SyncBusyError extends Error {}

/** Too many records would disappear; the user has to agree first. */
export class MassDeletionError extends Error {
  readonly count: number;
  readonly total: number;
  readonly onServer: boolean;

  constructor(count: number, total: number, onServer: boolean) {
    super(`${count} / ${total}`);
    this.count = count;
    this.total = total;
    this.onServer = onServer;
  }
}

/** The library could not be copied, so nothing was joined. */
export class BackupFailedError extends Error {}

export interface SyncReport {
  sent: number;
  received: number;
  /** False when other devices kept writing; the next run continues. */
  finished: boolean;
}

export interface OpenConflict {
  key: string;
  field: "rating" | "note";
  media: string;
  local: number | string | null;
  server: number | string | null;
}

export function syncState(reader: Reader): State {
  return reader.get<State>("state", "sync") ?? { library_id: null, cursor: 0, last_success_at: null };
}

function guard(count: number, total: number, onServer: boolean): void {
  if (count > MASS_DELETE_COUNT && count > total * MASS_DELETE_SHARE) {
    throw new MassDeletionError(count, total, onServer);
  }
}

const conflictKey = (key: string, field: string): string => `${key}|${field}`;

function forget(tx: Tx, libraryId: string | null): void {
  for (const space of ["base", "pending", "conflict"]) tx.clear(space);
  tx.set("state", "sync", { library_id: libraryId, cursor: 0, last_success_at: null });
}

/**
 * Local records as the merge sees them, and the fields awaiting a choice.
 *
 * A field awaiting a choice reads as the agreed value: it neither counts as a
 * local change nor gets lost, since writing skips it.
 */
function localView(reader: Reader, base: Map<string, Base>) {
  const local = new Map(reader.entries<Obj>("record"));
  const waiting = new Set<string>();
  const settled: string[] = [];
  for (const [id] of reader.entries("conflict")) {
    const [key = "", field = ""] = id.split("|");
    const agreed = { ...DEFAULTS.title, ...base.get(key)?.value };
    const mine = local.get(key) ?? DEFAULTS.title;
    if (same(mine[field], agreed[field])) {
      settled.push(id);
      continue;
    }
    waiting.add(id);
    const value = { ...mine, [field]: agreed[field] ?? null };
    if (isDefault("title", value)) local.delete(key);
    else local.set(key, value);
  }
  return { local, waiting, settled };
}

function outgoing(reader: Reader): { changes: Change[]; total: number } {
  const base = new Map(reader.entries<Base>("base"));
  const { local } = localView(reader, base);
  const changes: Change[] = [];
  for (const key of [...new Set([...local.keys(), ...base.keys()])].sort()) {
    if (kindOf(key) === null) continue;
    const agreed = base.get(key);
    const value = local.get(key) ?? null;
    if (!same(value, agreed?.value ?? null)) changes.push({ key, value, base_version: agreed?.version ?? 0 });
  }
  return { changes, total: [...base.values()].filter((row) => row.value !== null).length };
}

/** Records the server has not seen. */
export function waitingCount(reader: Reader): number {
  return outgoing(reader).changes.length;
}

export function openConflicts(reader: Reader): OpenConflict[] {
  // Asked after every change, and there is almost never one.
  if (!reader.entries("conflict").length) return [];
  const base = new Map(reader.entries<Base>("base"));
  return [...localView(reader, base).waiting].sort().map((id) => {
    const [key = "", field = ""] = id.split("|");
    const media = key.slice("title:".length);
    return {
      key,
      field: field as "rating" | "note",
      media,
      local: titleOf(reader, media)[field] as number | string | null,
      server: ({ ...DEFAULTS.title, ...base.get(key)?.value } as Obj)[field] as number | string | null,
    };
  });
}

/** Settle one field; a choice that is no longer needed is ignored. */
export function resolveConflict(tx: Tx, conflict: OpenConflict, keep: "local" | "server"): void {
  const id = conflictKey(conflict.key, conflict.field);
  if (tx.get("conflict", id) === undefined) return;
  if (keep === "server") {
    const agreed: Obj = { ...DEFAULTS.title, ...tx.get<Base>("base", conflict.key)?.value };
    putRecord(tx, conflict.key, {
      ...titleOf(tx, conflict.media), [conflict.field]: agreed[conflict.field] ?? null,
    });
  }
  tx.delete("conflict", id);
}

export class SyncEngine {
  private readonly store: Store;
  private readonly transport: Transport;
  private readonly backup: () => Promise<void>;
  private running = false;

  /** `backup` runs before a library is linked for the first time. */
  constructor(store: Store, transport: Transport, backup: () => Promise<void>) {
    this.store = store;
    this.transport = transport;
    this.backup = backup;
  }

  async sync(allowMassDelete = false): Promise<SyncReport> {
    if (this.running) throw new SyncBusyError();
    this.running = true;
    try {
      let [sent, received, finished] = [0, 0, false];
      for (let round = 0; round < MAX_ROUNDS; round += 1) {
        received += await this.pull(allowMassDelete);
        const changes = this.prepare(allowMassDelete);
        if (!changes.length) {
          finished = true;
          break;
        }
        sent += await this.push(changes);
      }
      if (finished) {
        this.store.write((tx) => tx.set("state", "sync", { ...syncState(tx), last_success_at: timestamp() }));
      }
      return { sent, received, finished };
    } finally {
      this.running = false;
    }
  }

  /** Forget the server; personal records stay on both sides. */
  disconnect(): void {
    if (this.running) throw new SyncBusyError();
    this.store.write((tx) => forget(tx, null));
  }

  private async pull(allowMassDelete: boolean): Promise<number> {
    let { library_id: libraryId, cursor } = syncState(this.store);
    const incoming = new Map<string, RemoteRecord>();
    let relinked = false;
    for (;;) {
      const response = await this.transport.exchange({ libraryId, cursor, changes: [] });
      if (response.libraryId !== libraryId) {
        // First link, or a server that is no longer the one we knew: without a
        // shared past both libraries are joined, not replaced.
        if (relinked) throw new Error("Sunucu her yanıtta başka kütüphane bildiriyor.");
        relinked = true;
        try {
          await this.backup();
        } catch {
          throw new BackupFailedError();
        }
        [libraryId, cursor] = [response.libraryId, 0];
        this.store.write((tx) => forget(tx, response.libraryId));
        incoming.clear();
        continue;
      }
      for (const record of response.records) incoming.set(record.key, record);
      cursor = response.cursor;
      if (!response.more) break;
    }
    return this.store.write((tx) => this.merge(tx, incoming, cursor, allowMassDelete));
  }

  private merge(tx: Tx, incoming: Map<string, RemoteRecord>, cursor: number, allowMassDelete: boolean): number {
    const state = syncState(tx);
    if (state.cursor !== cursor) tx.set("state", "sync", { ...state, cursor });
    const base = new Map(tx.entries<Base>("base"));
    const news = [...incoming.values()].filter(
      (record) => (base.get(record.key)?.version ?? -1) < record.version,
    );
    if (!news.length) return 0;
    const total = [...base.values()].filter((row) => row.value !== null).length;
    const { local, waiting, settled } = localView(tx, base);
    for (const id of settled) tx.delete("conflict", id);
    const editedShows = new Set(
      [...local.keys(), ...base.keys()]
        .filter((key) => kindOf(key) === "episode" && !same(local.get(key) ?? null, base.get(key)?.value ?? null))
        .map((key) => key.split(":")[1]),
    );
    const fresh = new Set([...local.keys()].filter((key) => !base.get(key)?.value));
    const desired = new Map<string, Obj | null>();
    let deleted = 0;
    for (const { key, value: theirs, version } of news) {
      validate(key, theirs);
      let agreed = base.get(key)?.value ?? null;
      const sent = tx.get<{ value: Json }>("pending", key);
      if (sent) {
        // Our own write whose answer was lost.
        if (same(sent.value, theirs)) agreed = theirs;
        tx.delete("pending", key);
      }
      tx.set("base", key, { value: theirs, version });
      const kind = kindOf(key);
      if (kind === null) continue;
      const mine = local.get(key) ?? null;
      const merged = merge(kind, agreed, mine, theirs);
      for (const name of merged.conflicts) {
        tx.set("conflict", conflictKey(key, name), true);
        waiting.add(conflictKey(key, name));
      }
      if (theirs === null || (agreed === null && mine === null)) fresh.add(key);
      if (!same(merged.value, mine)) {
        desired.set(key, merged.value);
        if (merged.value === null) deleted += 1;
      }
    }
    if (!allowMassDelete) guard(deleted, total, false);
    for (const kind of ["list", "tag"] as const) settleNames(kind, local, desired, fresh);
    for (const [key, given] of desired) {
      validate(key, given);
      let value = given;
      if (kindOf(key) === "title") {
        const current = titleOf(tx, key.slice("title:".length));
        for (const field of ["rating", "note"]) {
          if (waiting.has(conflictKey(key, field))) {
            value = { ...DEFAULTS.title, ...value, [field]: current[field] ?? null };
          }
        }
      }
      putRecord(tx, key, value);
    }
    if (desired.size) tidyOrders(tx);
    // Recount shows whose episodes changed both here and elsewhere. Watched
    // episodes alone must not bring a removed show back.
    const receivedShows = new Set(
      [...desired.keys()].filter((key) => kindOf(key) === "episode").map((key) => key.split(":")[1]),
    );
    for (const id of receivedShows) {
      if (editedShows.has(id) && titleOf(tx, `tv:${id}`).status !== null) refreshStatus(tx, Number(id), false);
    }
    return desired.size;
  }

  private prepare(allowMassDelete: boolean): Change[] {
    return this.store.write((tx) => {
      const { changes, total } = outgoing(tx);
      if (!allowMassDelete) guard(changes.filter((change) => change.value === null).length, total, true);
      tx.clear("pending");
      for (const change of changes) tx.set("pending", change.key, { value: change.value });
      return changes;
    });
  }

  /** Send changes; outdated ones come back with the next pull. */
  private async push(changes: Change[]): Promise<number> {
    const { library_id: libraryId, cursor } = syncState(this.store);
    let stored = 0;
    for (let start = 0; start < changes.length; start += MAX_CHANGES) {
      const part = changes.slice(start, start + MAX_CHANGES);
      const response = await this.transport.exchange({ libraryId, cursor, changes: part });
      if (response.libraryId !== libraryId) return stored;
      this.store.write((tx) => {
        for (const change of part) {
          const version = response.accepted.get(change.key);
          tx.delete("pending", change.key);
          if (version === undefined) continue;
          tx.set("base", change.key, { value: change.value, version });
          stored += 1;
        }
      });
    }
    return stored;
  }
}

/** Join lists created separately under one name; number other clashes. */
function settleNames(
  kind: "list" | "tag", local: Map<string, Obj>, desired: Map<string, Obj | null>, fresh: Set<string>,
): void {
  if (![...desired.keys()].some((key) => kindOf(key) === kind)) return;
  const current = new Map<string, Obj>();
  for (const [key, value] of [...local, ...desired]) {
    if (kindOf(key) !== kind) continue;
    if (isObj(value)) current.set(key, value);
    else current.delete(key);
  }
  const fold = (value: Obj | undefined): string => String(value?.["name"]).toLowerCase();
  const limit = NAME_LIMIT[kind] ?? 80;
  const taken = new Map<string, string>();
  for (const key of [...current.keys()].sort()) {
    const value = current.get(key) as Obj;
    const other = taken.get(fold(value));
    if (other === undefined) {
      taken.set(fold(value), key);
      continue;
    }
    if (fresh.has(key) && fresh.has(other)) {
      const joined = merge(kind, null, value, current.get(other) ?? null).value as Obj;
      current.set(other, joined);
      desired.set(other, joined);
      desired.set(key, null);
      continue;
    }
    const letters = [...String(value["name"])];
    let candidate = "";
    for (let number = 2; ; number += 1) {
      const suffix = ` (${number})`;
      candidate = letters.slice(0, limit - length(suffix)).join("") + suffix;
      const wanted = candidate.toLowerCase();
      if (![...current.values()].some((item) => fold(item) === wanted)) break;
    }
    const renamed = { ...value, name: candidate };
    current.set(key, renamed);
    desired.set(key, renamed);
    taken.set(candidate.toLowerCase(), key);
  }
}
