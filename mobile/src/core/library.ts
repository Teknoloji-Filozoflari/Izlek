/** Everything the user can change, and the lists the screens show. */

import { timestamp, type Obj } from "./json.ts";
import { metaOf, type Meta } from "./meta.ts";
import {
  length, NAME_LIMIT, NOTE_LIMIT, patchTitle, putRecord, tidyOrders, titleOf,
  type Episode, type List, type Media, type MediaKind, type Status, type Title,
} from "./records.ts";
import { episodesByShow, knownEpisodes, refreshStatus, released, statusChange } from "./shows.ts";
import type { Reader, Tx } from "./store.ts";

export const mediaOf = (kind: MediaKind, id: number): Media => `${kind}:${id}`;

export function splitMedia(media: string): { kind: MediaKind; id: number } {
  const [kind, id] = media.split(":");
  return { kind: kind as MediaKind, id: Number(id) };
}

/** The original title, or `Film #603` until TMDb has been asked. */
export function nameOf(reader: Reader, media: string): string {
  const { kind, id } = splitMedia(media);
  return metaOf(reader, media)?.title || `${kind === "movie" ? "Film" : "Dizi"} #${id}`;
}

// Titles -----------------------------------------------------------------------

/** `null` takes a title out of the library; rating, note and lists stay. */
export function setStatus(tx: Tx, media: string, status: Status | null, rewatch = false): void {
  patchTitle(tx, media, statusChange(titleOf(tx, media), status, true, rewatch));
  if (status === null) tidyOrders(tx);
}

export function setFavorite(tx: Tx, media: string, favorite: boolean): void {
  patchTitle(tx, media, { favorite });
}

export function setRating(tx: Tx, media: string, rating: number | null): void {
  patchTitle(tx, media, { rating });
}

export function setNote(tx: Tx, media: string, note: string): void {
  patchTitle(tx, media, { note: [...note.trim()].slice(0, NOTE_LIMIT).join("") });
}

// Episodes ---------------------------------------------------------------------

function putEpisode(tx: Tx, show: number, season: number, episode: number, change: Partial<Episode>): void {
  const key = `episode:${show}:${season}:${episode}`;
  const before = tx.get<Episode>("record", key);
  const value = { watched: false, watched_at: null, favorite: false, ...before, ...change } as Obj;
  if (change.watched !== undefined) {
    value["watched_at"] = !change.watched ? null : before?.watched ? before.watched_at : timestamp();
  }
  putRecord(tx, key, value);
}

export function setEpisode(tx: Tx, show: number, season: number, episode: number, watched: boolean): void {
  putEpisode(tx, show, season, episode, { watched });
  refreshStatus(tx, show, !watched);
}

export function setEpisodeFavorite(tx: Tx, show: number, season: number, episode: number, favorite: boolean): void {
  putEpisode(tx, show, season, episode, { favorite });
}

export class IncompleteError extends Error {}

/** Mark one season, or the whole show when `season` is `null`. */
export function setSeason(tx: Tx, show: number, season: number | null, watched: boolean): void {
  const meta = metaOf(tx, `tv:${show}`);
  const chosen = (meta?.seasons ?? []).filter((item) => (season === null ? item.number > 0 : item.number === season));
  if (watched && (!meta?.full || chosen.some((item) => item.episodes.length < item.count))) throw new IncompleteError();
  const known = knownEpisodes(meta, episodesByShow(tx).get(show) ?? new Map()).filter((item) =>
    season === null ? item.season > 0 || !watched : item.season === season,
  );
  for (const item of watched ? released(known) : known) {
    if (item.watched !== watched) putEpisode(tx, show, item.season, item.episode, { watched });
  }
  refreshStatus(tx, show, !watched);
}

// Lists ------------------------------------------------------------------------

export function uuid(): string {
  const hex = Array.from({ length: 32 }, () => Math.floor(Math.random() * 16));
  hex[12] = 4;
  hex[16] = ((hex[16] ?? 0) & 3) | 8;
  const text = hex.map((digit) => digit.toString(16)).join("");
  return [text.slice(0, 8), text.slice(8, 12), text.slice(12, 16), text.slice(16, 20), text.slice(20)].join("-");
}

export interface ListRow {
  id: string;
  list: List;
}

export function allLists(reader: Reader): ListRow[] {
  const ids = (reader.get<Obj>("record", "order:lists")?.["ids"] as string[] | undefined) ?? [];
  const place = new Map(ids.map((id, at) => [id, at]));
  return reader
    .entries<List>("record")
    .filter(([key]) => key.startsWith("list:"))
    .map(([key, list]) => ({ id: key.slice("list:".length), list }))
    .sort((a, b) => (place.get(a.id) ?? ids.length) - (place.get(b.id) ?? ids.length) || (a.id < b.id ? -1 : 1));
}

export class NameError extends Error {}

function cleanName(tx: Tx, typed: string, own: string | null): string {
  const name = typed.trim();
  const taken = allLists(tx).some((row) => row.id !== own && row.list.name.toLowerCase() === name.toLowerCase());
  if (!name || length(name) > (NAME_LIMIT["list"] ?? 200) || taken) throw new NameError();
  return name;
}

export function createList(tx: Tx, typed: string): string {
  const name = cleanName(tx, typed, null);
  const id = uuid();
  putRecord(tx, `list:${id}`, { name, is_universe: false, created_at: timestamp(), items: [] });
  tidyOrders(tx);
  return id;
}

export function renameList(tx: Tx, id: string, typed: string): void {
  const list = tx.get<List>("record", `list:${id}`);
  if (list) putRecord(tx, `list:${id}`, { ...list, name: cleanName(tx, typed, id) });
}

export function deleteList(tx: Tx, id: string): void {
  putRecord(tx, `list:${id}`, null);
  tidyOrders(tx);
}

export function setInList(tx: Tx, id: string, media: string, wanted: boolean): void {
  const list = tx.get<List>("record", `list:${id}`);
  if (!list || list.items.some((item) => item.media === media) === wanted) return;
  const items = wanted
    ? [...list.items, { media, added_at: timestamp() }]
    : list.items.filter((item) => item.media !== media);
  putRecord(tx, `list:${id}`, { ...list, items });
}

export function moveInList(tx: Tx, id: string, media: string, step: -1 | 1): void {
  const list = tx.get<List>("record", `list:${id}`);
  const from = list?.items.findIndex((item) => item.media === media) ?? -1;
  if (!list || from < 0 || from + step < 0 || from + step >= list.items.length) return;
  const items = [...list.items];
  items.splice(from + step, 0, ...items.splice(from, 1));
  putRecord(tx, `list:${id}`, { ...list, items });
}

// Library ----------------------------------------------------------------------

export type Sort = "custom" | "recent" | "title" | "year" | "score";
export type Show = "all" | Status | "favorites";

export interface LibraryItem {
  media: Media;
  title: Title;
  name: string;
  meta: Meta | undefined;
}

export interface Filter {
  show: Show;
  genre: number | null;
  sort: Sort;
  text?: string;
}

/** Favourites also hold titles that are not in the library, as on the desktop. */
export function library(reader: Reader, kind: MediaKind, filter: Filter): LibraryItem[] {
  const ids = (reader.get<Obj>("record", `order:${kind}`)?.["ids"] as string[] | undefined) ?? [];
  const place = new Map(ids.map((media, at) => [media, at]));
  const wanted = filter.text?.trim().toLowerCase() ?? "";
  const items: LibraryItem[] = [];
  for (const [key, title] of reader.entries<Title>("record")) {
    if (!key.startsWith(`title:${kind}:`)) continue;
    const media = key.slice("title:".length) as Media;
    if (filter.show === "favorites" ? !title.favorite : title.status === null) continue;
    if (filter.show !== "favorites" && filter.show !== "all" && title.status !== filter.show) continue;
    const meta = metaOf(reader, media);
    if (filter.genre !== null && !meta?.genres.some(([id]) => id === filter.genre)) continue;
    const name = nameOf(reader, media);
    if (wanted && !`${name}\n${meta?.localTitle ?? ""}`.toLowerCase().includes(wanted)) continue;
    items.push({ media, title, name, meta });
  }
  const text = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);
  const recent = (a: LibraryItem, b: LibraryItem) => text(b.title.added_at ?? "", a.title.added_at ?? "");
  const by: { [sort in Sort]: (a: LibraryItem, b: LibraryItem) => number } = {
    custom: (a, b) => (place.get(a.media) ?? ids.length) - (place.get(b.media) ?? ids.length) || recent(a, b),
    recent,
    title: (a, b) => a.name.localeCompare(b.name),
    year: (a, b) => text(b.meta?.date ?? "", a.meta?.date ?? ""),
    score: (a, b) => (b.meta?.vote ?? 0) - (a.meta?.vote ?? 0),
  };
  return items.sort((a, b) => by[filter.sort](a, b) || text(a.media, b.media));
}

/** Genres present in this part of the library, for the filter. */
export function genresOf(reader: Reader, kind: MediaKind): [number, string][] {
  const found = new Map<number, string>();
  for (const item of library(reader, kind, { show: "all", genre: null, sort: "recent" })) {
    for (const [id, name] of item.meta?.genres ?? []) found.set(id, name);
  }
  return [...found].sort((a, b) => a[1].localeCompare(b[1]));
}

/** Every title that personal data mentions. */
/** Kept on purpose: followed, favourite or in a list. */
export function isSaved(reader: Reader, media: string): boolean {
  const { status, favorite } = titleOf(reader, media);
  return status !== null || favorite || allLists(reader).some(({ list }) => list.items.some((item) => item.media === media));
}

export function mentioned(reader: Reader): Set<string> {
  const result = new Set<string>();
  for (const [key, value] of reader.entries<Obj>("record")) {
    if (key.startsWith("title:")) result.add(key.slice("title:".length));
    else if (key.startsWith("episode:")) result.add(`tv:${key.split(":")[1]}`);
    else for (const item of (value["items"] as Obj[] | undefined) ?? []) result.add(String(item["media"]));
  }
  return result;
}

