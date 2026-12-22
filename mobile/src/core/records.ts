/** Keys and checks of the personal records shared with the desktop. */

import { isObj, same, timestamp, type Json, type Obj } from "./json.ts";
import { DEFAULTS, isDefault, type Kind } from "./merge.ts";
import type { Reader, Tx } from "./store.ts";

export type MediaKind = "movie" | "tv";
export type Status = "PLANNED" | "WATCHING" | "WATCHED";
/** Such as `movie:603`. */
export type Media = `${MediaKind}:${number}`;

export type Title = Obj & {
  status: Status | null;
  status_is_manual: boolean;
  watched_at: string | null;
  rewatch_count: number;
  favorite: boolean;
  rating: number | null;
  note: string;
  dismissed: boolean;
  added_at: string | null;
};
export type Episode = Obj & { watched: boolean; watched_at: string | null; favorite: boolean };
export type Member = Obj & { media: string; added_at: string };
export type List = Obj & { name: string; is_universe: boolean; created_at: string; items: Member[] };

const NUMBER = "[1-9]\\d{0,17}";
const UUID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}";
const MEDIA = `(?:movie|tv):${NUMBER}`;
const KEYS: { [kind in Kind]: RegExp } = {
  title: new RegExp(`^title:${MEDIA}$`),
  episode: new RegExp(`^episode:${NUMBER}:\\d{1,6}:\\d{1,6}$`),
  list: new RegExp(`^list:${UUID}$`),
  tag: new RegExp(`^tag:${UUID}$`),
  person: new RegExp(`^person:${NUMBER}$`),
  order: /^order:(?:movie|tv|lists)$/,
};
const MEDIA_ONLY = new RegExp(`^${MEDIA}$`);
const TIME = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z$/;

export const NOTE_LIMIT = 2000;
export const NAME_LIMIT: { [kind: string]: number } = { list: 200, tag: 80 };

/** The server sent a record this İzlek cannot store. */
export class SyncDataError extends Error {}

/** The record kind, or `null` for one this version does not know. */
export function kindOf(key: string): Kind | null {
  const kind = key.slice(0, Math.max(0, key.indexOf(":"))) as Kind;
  return Object.hasOwn(KEYS, kind) && KEYS[kind].test(key) ? kind : null;
}

/** Characters as Python and the server count them. */
export const length = (text: string): number => [...text].length;

type Check = (value: Json | undefined) => boolean;
const flag: Check = (value) => typeof value === "boolean";
const whole = (low: number, high: number): Check => (value) =>
  Number.isInteger(value) && (value as number) >= low && (value as number) <= high;
const text = (low: number, high: number): Check => (value) =>
  typeof value === "string" && length(value) >= low && length(value) <= high;
const oneOf = (...allowed: Json[]): Check => (value) => allowed.includes(value ?? "");
const orNull = (check: Check): Check => (value) => value === null || check(value);
const time: Check = (value) => {
  if (typeof value !== "string" || !TIME.test(value)) return false;
  const moment = Date.parse(value.slice(0, 23) + "Z");
  // A day such as 31 February rolls over instead of failing.
  return !Number.isNaN(moment) && new Date(moment).toISOString().slice(0, 19) === value.slice(0, 19);
};
const items: Check = (value) => {
  if (!Array.isArray(value)) return false;
  const seen = new Set<Json>();
  return value.every((item) => {
    if (!isObj(item) || typeof item["media"] !== "string" || !MEDIA_ONLY.test(item["media"])) return false;
    if (!time(item["added_at"]) || seen.has(item["media"])) return false;
    seen.add(item["media"]);
    return true;
  });
};
const ids: Check = (value) =>
  Array.isArray(value) && value.every((id) => typeof id === "string") && new Set(value).size === value.length;

const FIELDS: { [kind in Kind]: { [name: string]: Check } } = {
  title: {
    status: orNull(oneOf("PLANNED", "WATCHING", "WATCHED")),
    status_is_manual: flag,
    watched_at: orNull(time),
    rewatch_count: whole(0, 1_000_000),
    favorite: flag,
    rating: orNull(whole(1, 10)),
    note: text(0, NOTE_LIMIT),
    dismissed: flag,
    added_at: orNull(time),
  },
  episode: { watched: flag, watched_at: orNull(time), favorite: flag },
  list: { name: text(1, 200), is_universe: flag, created_at: time, items },
  tag: { name: text(1, 80), created_at: time, items },
  person: { role: oneOf("actor", "director"), followed_at: time },
  order: { ids },
};

/** Refuse a value that would break or silently corrupt the library. */
export function validate(key: string, value: Obj | null): void {
  const kind = kindOf(key);
  if (kind === null || value === null) return;
  for (const [name, check] of Object.entries(FIELDS[kind])) {
    if (!isObj(value) || !check(value[name])) {
      throw new SyncDataError(`Sunucudaki kayıt okunamadı: ${key} (${name})`);
    }
  }
}

export function titleOf(reader: Reader, media: string): Title {
  return { ...DEFAULTS.title, ...reader.get<Obj>("record", `title:${media}`) } as Title;
}

/** Store one record; a title or episode with nothing personal is removed. */
export function putRecord(tx: Tx, key: string, value: Obj | null): void {
  const kind = kindOf(key);
  if (kind === null) throw new SyncDataError(`Bilinmeyen kayıt: ${key}`);
  const empty = value === null || ((kind === "title" || kind === "episode") && isDefault(kind, value));
  if (same(empty ? undefined : value, tx.get("record", key))) return;
  tx.set("record", key, empty ? undefined : value);
  // Backups are merged by the time a title last changed on this device.
  if (kind === "title") tx.set("stamp", key.slice("title:".length), timestamp());
}

export function patchTitle(tx: Tx, media: string, change: Partial<Title>): void {
  const before = titleOf(tx, media);
  putRecord(tx, `title:${media}`, {
    ...before, ...change, added_at: before.added_at ?? timestamp(),
  } as Obj);
}

/** Drop what is gone from the saved orders and add lists they do not name. */
export function tidyOrders(tx: Tx): void {
  const store = (key: string, wanted: string[]): void => {
    const saved = tx.get<Obj>("record", key);
    if (!same(wanted, saved?.["ids"] ?? [])) {
      putRecord(tx, key, wanted.length ? { ...saved, ids: wanted } : null);
    }
  };
  for (const kind of ["movie", "tv"]) {
    const ids = (tx.get<Obj>("record", `order:${kind}`)?.["ids"] as string[] | undefined) ?? [];
    store(`order:${kind}`, ids.filter((media) => titleOf(tx, media).status !== null));
  }
  const lists = tx.entries("record").filter(([key]) => key.startsWith("list:")).map(([key]) => key.slice(5));
  const known = new Set(lists);
  const ids = (tx.get<Obj>("record", "order:lists")?.["ids"] as string[] | undefined) ?? [];
  const named = new Set(ids);
  store("order:lists", [...ids.filter((id) => known.has(id)), ...lists.filter((id) => !named.has(id)).sort()]);
}
