/**
 * İzlek JSON (schema 6), the same file the desktop writes and reads.
 *
 * Importing joins the file with the library and deletes nothing. The rules are
 * those of `src/izlek/services/transfer.py`; `sync-spec/backup.json` is run by both.
 */

import { earliest, isObj, timestamp, type Json, type Obj } from "./json.ts";
import { allLists, mediaOf, mentioned, nameOf, splitMedia, uuid } from "./library.ts";
import { emptyMeta, metaOf, type EpisodeMeta, type Meta } from "./meta.ts";
import {
  putRecord, tidyOrders, titleOf, validate, type Episode, type List, type MediaKind, type Member, type Title,
} from "./records.ts";
import type { Reader, Store, Tx } from "./store.ts";
import { metaFrom } from "./tmdb.ts";

const SCHEMA = 6;
export const MAX_FILE_BYTES = 64 * 1024 * 1024;

export class BackupError extends Error {
  readonly code: "not_izlek" | "newer" | "broken";

  constructor(code: BackupError["code"], where = "") {
    super(where || code);
    this.code = code;
  }
}

export interface Summary {
  movies: number;
  shows: number;
  episodes: number;
  lists: number;
}

type Person = { name: string; profile_path: string | null };

// Writing ----------------------------------------------------------------------

export function exportBackup(reader: Reader, version: string): Obj {
  const now = timestamp();
  const records = reader.entries<Obj>("record");
  const episodes = records.filter(([key]) => key.startsWith("episode:")).map(([key, value]) => {
    const [show = 0, season = 0, episode = 0] = key.split(":").slice(1).map(Number);
    return { show, season, episode, value: value as Episode };
  });
  const own = new Map<number, typeof episodes>();
  for (const item of episodes) own.set(item.show, [...(own.get(item.show) ?? []), item]);
  const reference = (media: string) => {
    const { kind, id } = splitMedia(media);
    return { tmdb_id: id, media_type: kind === "movie" ? "MOVIE" : "TV" };
  };
  const place = new Map<string, number>();
  for (const kind of ["movie", "tv"]) {
    const ids = (reader.get<Obj>("record", `order:${kind}`)?.["ids"] as string[] | undefined) ?? [];
    ids.forEach((media, at) => place.set(media, at));
  }
  const media = [...mentioned(reader)].sort().map((name): Obj => {
    const { kind, id } = splitMedia(name);
    const meta = metaOf(reader, name);
    const seasons = new Map<number, Map<number, EpisodeMeta>>();
    const put = (season: number, episode: EpisodeMeta) => {
      if (!seasons.has(season)) seasons.set(season, new Map());
      if (!seasons.get(season)?.has(episode[0])) seasons.get(season)?.set(episode[0], episode);
    };
    if (kind === "tv") {
      for (const season of meta?.seasons ?? []) for (const item of season.episodes) put(season.number, item);
      for (const item of own.get(id) ?? []) put(item.season, [item.episode, "", null, null]);
    }
    return {
      ...reference(name),
      original_title: [...nameOf(reader, name)].slice(0, 500).join(""),
      poster_path: meta?.poster ?? null,
      backdrop_path: meta?.backdrop ?? null,
      release_date: kind === "movie" ? (meta?.date ?? null) : null,
      first_air_date: kind === "tv" ? (meta?.date ?? null) : null,
      runtime: meta?.runtime ?? null,
      // Without a time the desktop keeps its own, richer details.
      last_synced_at: null,
      created_at: now,
      updated_at: now,
      seasons: [...seasons].sort((a, b) => a[0] - b[0]).map(([number, items]) => ({
        season_number: number,
        name: meta?.seasons.find((season) => season.number === number)?.name || null,
        episodes: [...items.values()].sort((a, b) => a[0] - b[0]).map(([episode, title, air, minutes]) => ({
          episode_number: episode, name: title || null, air_date: air, runtime: minutes,
        })),
      })),
    };
  });
  const titles = records.filter(([key]) => key.startsWith("title:")).map(([key, value]) => ({
    media: key.slice("title:".length), value: value as Title,
  }));
  return {
    schema_version: SCHEMA,
    exported_at: now,
    app_version: version,
    media,
    tracking: titles.map(({ media: name, value }) => ({
      ...reference(name),
      status: value.status,
      status_is_manual: value.status_is_manual,
      sort_order: place.get(name) ?? null,
      personal_rating: value.rating,
      personal_note: value.note,
      dismissed: value.dismissed,
      watched_at: value.watched_at,
      rewatch_count: value.rewatch_count,
      added_at: value.added_at ?? now,
      updated_at: reader.get<string>("stamp", name) ?? now,
    })),
    episodes: episodes.map(({ show, season, episode, value }) => ({
      tmdb_id: show, media_type: "TV", season_number: season, episode_number: episode,
      watched: value.watched, watched_at: value.watched_at, favorite: value.favorite,
    })),
    favorites: titles.filter(({ value }) => value.favorite).map(({ media: name }) => reference(name)),
    lists: allLists(reader).map(({ list }, at) => ({
      name: list.name,
      sort_order: at,
      created_at: list.created_at,
      is_universe: list.is_universe,
      items: list.items.map((item, index) => ({
        ...reference(item.media), sort_order: index, added_at: item.added_at,
      })),
    })),
    tags: records.filter(([key]) => key.startsWith("tag:")).map(([, tag]) => ({
      name: tag["name"] ?? "",
      created_at: tag["created_at"] ?? now,
      items: ((tag["items"] ?? []) as Member[]).map((item) => ({ ...reference(item.media), added_at: item.added_at })),
    })),
    followed_people: records.filter(([key]) => key.startsWith("person:")).map(([key, value]) => {
      const id = key.slice("person:".length);
      const person = reader.get<Person>("person", id);
      return {
        tmdb_id: Number(id), name: person?.name || `Kişi #${id}`, role: value["role"] ?? "actor",
        profile_path: person?.profile_path ?? null, followed_at: value["followed_at"] ?? now,
      };
    }),
  };
}

// Reading ----------------------------------------------------------------------

const TIME = /^(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d)(?::(\d\d)(?:\.(\d{1,9}))?)?(Z|[+-]\d\d:?\d\d)?$/;

class Reading {
  readonly where: string;
  readonly value: Obj;

  constructor(value: Json | undefined, where: string) {
    if (!isObj(value)) throw new BackupError("broken", where);
    this.value = value;
    this.where = where;
  }

  fail(name: string): never {
    throw new BackupError("broken", `${this.where}.${name}`);
  }

  has(name: string): boolean {
    return this.value[name] !== undefined && this.value[name] !== null;
  }

  list(name: string, required = true): Reading[] {
    const found = this.value[name];
    if (found === undefined && !required) return [];
    if (!Array.isArray(found)) this.fail(name);
    return found.map((item, at) => new Reading(item, `${this.where}.${name}.${at}`));
  }

  number(name: string, low = 0, high = Number.MAX_SAFE_INTEGER): number {
    const found = this.value[name];
    if (typeof found !== "number" || !Number.isInteger(found) || found < low || found > high) this.fail(name);
    return found;
  }

  flag(name: string, fallback?: boolean): boolean {
    const found = this.value[name];
    if (found === undefined && fallback !== undefined) return fallback;
    if (typeof found !== "boolean") this.fail(name);
    return found;
  }

  text(name: string, high: number): string {
    const found = this.value[name];
    if (typeof found !== "string" || !found.trim() || [...found].length > high) this.fail(name);
    return found;
  }

  time(name: string): string {
    const match = typeof this.value[name] === "string" ? TIME.exec(this.value[name]) : null;
    if (!match) this.fail(name);
    const [, date, clock, seconds = "00", fraction = "", zone = "Z"] = match;
    const moment = Date.parse(`${date}T${clock}:${seconds}${zone.replace(/^([+-]\d\d)(\d\d)$/, "$1:$2")}`);
    if (Number.isNaN(moment)) this.fail(name);
    return `${new Date(moment).toISOString().slice(0, 19)}.${fraction.slice(0, 6).padEnd(6, "0")}Z`;
  }

  optionalTime(name: string): string | null {
    return this.has(name) ? this.time(name) : null;
  }

  media(): string {
    const type = this.value["media_type"];
    if (type !== "MOVIE" && type !== "TV") this.fail("media_type");
    return mediaOf(type === "MOVIE" ? "movie" : "tv", this.number("tmdb_id", 1));
  }
}

/** Check the whole file before anything is changed. */
export function readBackup(content: string): Obj {
  let parsed: Json;
  try {
    parsed = JSON.parse(content.replace(/^\uFEFF/, "")) as Json;
  } catch {
    throw new BackupError("not_izlek");
  }
  const version = isObj(parsed) ? parsed["schema_version"] : undefined;
  if (!isObj(parsed) || typeof version !== "number" || !Number.isInteger(version) || version < 1) {
    throw new BackupError("not_izlek");
  }
  if (version > SCHEMA) throw new BackupError("newer");
  return parsed;
}

export function summaryOf(document: Obj): Summary {
  const count = (name: string): Obj[] => (Array.isArray(document[name]) ? (document[name] as Json[]).filter(isObj) : []);
  const media = count("media");
  return {
    movies: media.filter((item) => item["media_type"] === "MOVIE").length,
    shows: media.filter((item) => item["media_type"] === "TV").length,
    episodes: count("episodes").filter((item) => item["watched"] === true).length,
    lists: count("lists").length,
  };
}

function importedMeta(row: Reading, kind: MediaKind, region: string): Meta {
  const seasons = new Map<number, Obj>();
  for (const season of row.list("seasons", false)) {
    seasons.set(season.number("season_number"), {
      name: season.value["name"] ?? "",
      episodes: season.list("episodes", false).map((item) => ({
        ...item.value, episode_number: item.number("episode_number"),
      })),
    });
  }
  const metadata = isObj(row.value["metadata"]) ? row.value["metadata"] : {};
  const detail = isObj(metadata["detail"]) ? metadata["detail"] : null;
  const meta = metaFrom(kind, {
    ...(detail ?? {}),
    ...(metadata["providers"] ? { "watch/providers": metadata["providers"] } : {}),
  }, seasons, region);
  const saved = [...seasons].sort((a, b) => a[0] - b[0]);
  if (!detail) {
    meta.seasons = saved.map(([number, season]) => ({
      number, name: String(season["name"] ?? ""), count: (season["episodes"] as Json[]).length,
      episodes: metaFrom("tv", { seasons: [{ season_number: number }] }, new Map([[number, season]]), region)
        .seasons[0]?.episodes ?? [],
    }));
  }
  const text = (name: string): string | null => (typeof row.value[name] === "string" ? (row.value[name] as string) : null);
  return {
    ...emptyMeta(row.text("original_title", 500)), ...meta,
    title: row.text("original_title", 500),
    localTitle: meta.localTitle || row.text("original_title", 500),
    poster: text("poster_path") ?? meta.poster,
    backdrop: text("backdrop_path") ?? meta.backdrop,
    date: text("release_date") ?? text("first_air_date") ?? meta.date,
    runtime: typeof row.value["runtime"] === "number" ? row.value["runtime"] : meta.runtime,
    full: detail !== null,
    fetchedAt: row.optionalTime("last_synced_at") ?? row.time("created_at"),
  };
}

/** Join a file from `readBackup` with the library; throws before any change. */
export function importBackup(tx: Tx, document: Obj, region = ""): void {
  const file = new Reading(document, "dosya");
  const known = new Set<string>();
  const knownEpisodes = new Set<string>();
  for (const row of file.list("media")) {
    const media = row.media();
    known.add(media);
    const { kind, id } = splitMedia(media);
    const meta = importedMeta(row, kind, region);
    for (const season of row.list("seasons", false)) {
      for (const item of season.list("episodes", false)) {
        knownEpisodes.add(`${id}:${season.number("season_number")}:${item.number("episode_number")}`);
      }
    }
    const current = metaOf(tx, media);
    if (!current || (!current.full && meta.full) || (current.full === meta.full && (current.fetchedAt ?? "") < (meta.fetchedAt ?? ""))) {
      tx.set("meta", media, meta);
    }
  }
  const mediaIn = (row: Reading): string => {
    const media = row.media();
    return known.has(media) ? media : row.fail("tmdb_id");
  };

  const applied = new Map<string, string>();
  const addedAt = new Map<string, string>();
  const positions = new Map<string, number>();
  for (const kind of ["movie", "tv"]) {
    const ids = (tx.get<Obj>("record", `order:${kind}`)?.["ids"] as string[] | undefined) ?? [];
    ids.forEach((media, at) => positions.set(media, at));
  }
  for (const row of file.list("tracking")) {
    const media = mediaIn(row);
    const before = titleOf(tx, media);
    const exists = tx.get("record", `title:${media}`) !== undefined;
    const updated = row.time("updated_at");
    const added = row.time("added_at");
    addedAt.set(media, added);
    const status = row.value["status"] ?? null;
    if (status !== null && status !== "PLANNED" && status !== "WATCHING" && status !== "WATCHED") row.fail("status");
    const manual = row.flag("status_is_manual", false);
    if (exists && updated < (tx.get<string>("stamp", media) ?? "")) continue;
    const given = (name: string): boolean => row.value[name] !== undefined;
    const value: Obj = {
      ...before,
      status,
      status_is_manual: manual && status !== null,
      // Fields that an older schema did not have keep their local value.
      ...(given("personal_rating") ? { rating: row.has("personal_rating") ? row.number("personal_rating", 1, 10) : null } : {}),
      ...(row.has("personal_note") ? { note: row.value["personal_note"] ?? "" } : {}),
      ...(row.has("dismissed") ? { dismissed: row.flag("dismissed") } : {}),
      ...(given("watched_at") ? { watched_at: row.optionalTime("watched_at") } : {}),
      ...(given("rewatch_count") ? { rewatch_count: row.number("rewatch_count", 0, 1_000_000) } : {}),
      added_at: earliest(before.added_at, added),
    };
    check(`title:${media}`, value, row);
    putRecord(tx, `title:${media}`, value);
    applied.set(media, updated);
    if (row.has("sort_order")) positions.set(media, row.number("sort_order"));
  }
  for (const row of file.list("favorites")) {
    const media = mediaIn(row);
    const before = titleOf(tx, media);
    putRecord(tx, `title:${media}`, { ...before, favorite: true, added_at: before.added_at ?? addedAt.get(media) ?? timestamp() });
  }
  for (const [media, updated] of applied) tx.set("stamp", media, updated);
  for (const kind of ["movie", "tv"]) {
    const key = `order:${kind}`;
    const ids = [...positions].filter(([media]) => media.startsWith(`${kind}:`))
      .sort((a, b) => a[1] - b[1] || (a[0] < b[0] ? -1 : 1)).map(([media]) => media);
    if (ids.length) putRecord(tx, key, { ...tx.get<Obj>("record", key), ids });
  }

  for (const row of file.list("episodes")) {
    const numbers = [row.number("tmdb_id", 1), row.number("season_number"), row.number("episode_number")].join(":");
    if (row.value["media_type"] !== undefined && row.value["media_type"] !== "TV") row.fail("media_type");
    if (!knownEpisodes.has(numbers)) row.fail("episode_number");
    const key = `episode:${numbers}`;
    const before = tx.get<Episode>("record", key);
    const watched = row.flag("watched");
    const at = row.optionalTime("watched_at");
    const value: Obj = { watched: false, watched_at: null, favorite: false, ...before };
    if (watched && !before?.watched) Object.assign(value, { watched, watched_at: at });
    else if (watched && at && at > (before?.watched_at ?? "")) value["watched_at"] = at;
    if (row.flag("favorite", false)) value["favorite"] = true;
    check(key, value, row);
    putRecord(tx, key, value);
  }

  importCollections(tx, file, "list", mediaIn);
  importCollections(tx, file, "tag", mediaIn);
  for (const row of file.list("followed_people", false)) {
    const id = row.number("tmdb_id", 1);
    if (tx.get("record", `person:${id}`)) continue;
    const value: Obj = { role: row.value["role"] ?? null, followed_at: row.time("followed_at") };
    check(`person:${id}`, value, row);
    putRecord(tx, `person:${id}`, value);
    tx.set("person", String(id), { name: row.text("name", 300), profile_path: row.value["profile_path"] ?? null });
  }
  tidyOrders(tx);
}

function check(key: string, value: Obj, row: Reading): void {
  try {
    validate(key, value);
  } catch {
    throw new BackupError("broken", row.where);
  }
}

function importCollections(tx: Tx, file: Reading, kind: "list" | "tag", mediaIn: (row: Reading) => string): void {
  const rows = file.list(kind === "list" ? "lists" : "tags", kind === "list");
  const clean = (name: string) => (kind === "list" ? name.trim() : name.split(/\s+/).filter(Boolean).join(" "));
  const saved = kind === "list"
    ? allLists(tx).map(({ id, list }) => [id, list] as [string, List])
    : tx.entries<List>("record").filter(([key]) => key.startsWith("tag:")).map(([key, tag]) => [key.slice(4), tag] as [string, List]);
  const byName = new Map(saved.map(([id, value]) => [value.name.toLowerCase(), { id, value: value as Obj }]));
  const order = saved.map(([id], at) => ({ id, at }));
  for (const row of rows) {
    const name = clean(row.text("name", kind === "list" ? 200 : 80));
    const found = byName.get(name.toLowerCase());
    const id = found?.id ?? uuid();
    const value: Obj = found ? { ...found.value } : {
      name, created_at: row.time("created_at"), items: [], ...(kind === "list" ? { is_universe: false } : {}),
    };
    if (kind === "list") {
      if (row.flag("is_universe", false)) value["is_universe"] = true;
      if (!found) order.push({ id, at: row.number("sort_order") });
    }
    const members = (value["items"] as Member[]).map((item, at) => ({ item, at }));
    for (const member of row.list("items", false)) {
      const media = mediaIn(member);
      if (members.some(({ item }) => item.media === media)) continue;
      members.push({ item: { media, added_at: member.time("added_at") }, at: kind === "list" ? member.number("sort_order") : 0 });
    }
    // Sorting keeps equal positions in place: own entries stay first.
    if (kind === "list") members.sort((a, b) => a.at - b.at);
    else members.sort((a, b) => (a.item.media < b.item.media ? -1 : 1));
    const next = { ...value, items: members.map(({ item }) => item) };
    check(`${kind}:${id}`, next, row);
    putRecord(tx, `${kind}:${id}`, next);
    byName.set(name.toLowerCase(), { id, value: next });
  }
  if (kind === "list" && order.length) {
    order.sort((a, b) => a.at - b.at);
    putRecord(tx, "order:lists", { ...tx.get<Obj>("record", "order:lists"), ids: order.map(({ id }) => id) });
  }
}

/** The file as the user keeps it. */
export function backupText(store: Store, version: string): string {
  return JSON.stringify(exportBackup(store, version), null, 2);
}
