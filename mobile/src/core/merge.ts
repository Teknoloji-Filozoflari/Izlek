/**
 * Three-way merge of one record: last agreed value, this device, the server.
 *
 * The same rules as `src/izlek/sync/merge.py`; both run `sync-spec/merge.json`,
 * so change them together. `null` means the record is absent.
 */

import { earliest, latest, same, type Json, type Obj } from "./json.ts";

export type Kind = "title" | "episode" | "list" | "tag" | "person" | "order";

export const DEFAULTS: { title: Obj; episode: Obj } = {
  title: {
    status: null,
    status_is_manual: false,
    watched_at: null,
    rewatch_count: 0,
    favorite: false,
    rating: null,
    note: "",
    dismissed: false,
    added_at: null,
  },
  episode: { watched: false, watched_at: null, favorite: false },
};
/** Fields only the user can decide when both sides changed them. */
const ASK_FIELDS = ["rating", "note"];
const RANK: { [status: string]: number } = { null: 0, PLANNED: 1, WATCHING: 2, WATCHED: 3 };

export interface Merged {
  /** Holds the server's side of every field in `conflicts`. */
  value: Obj | null;
  conflicts: string[];
}

/** A title or episode with nothing personal in it counts as absent. */
export function isDefault(kind: "title" | "episode", value: Obj): boolean {
  const defaults = DEFAULTS[kind];
  return Object.entries(value).every(
    ([name, item]) => name in defaults && (name === "added_at" || same(item, defaults[name])),
  );
}

/** Take the side that changed; `both` decides when both did. */
function pick<T extends Json>(base: Json, mine: T, theirs: T, both?: (mine: T, theirs: T) => T): T {
  if (same(mine, base) || same(mine, theirs)) return theirs;
  if (same(theirs, base)) return mine;
  return both ? both(mine, theirs) : theirs;
}

const value = (side: Obj, name: string): Json => side[name] ?? null;
const either = (a: Json, b: Json): Json => Boolean(a) || Boolean(b);

/** Merge fields a newer İzlek added; a missing field equals `null`. */
function otherFields(base: Obj, mine: Obj, theirs: Obj, handled: readonly string[]): Obj {
  const result: Obj = {};
  for (const name of Object.keys({ ...base, ...mine, ...theirs })) {
    if (handled.includes(name)) continue;
    const picked = pick(value(base, name), value(mine, name), value(theirs, name));
    if (picked !== null) result[name] = picked;
  }
  return result;
}

function mergeTitle(base: Obj, mine: Obj, theirs: Obj): Merged {
  const group = (side: Obj): Json[] => [
    value(side, "status"), value(side, "status_is_manual"), value(side, "watched_at"),
  ];
  const [status, manual, watchedAt] = pick(group(base), group(mine), group(theirs), (ours, others) => {
    const [ourRank, theirRank] = [RANK[String(ours[0])] ?? 0, RANK[String(others[0])] ?? 0];
    if (ourRank !== theirRank) return ourRank > theirRank ? ours : others;
    return [
      ours[0] ?? null,
      either(ours[1] ?? null, others[1] ?? null),
      latest(ours[2] as string | null, others[2] as string | null),
    ];
  });
  const result: Obj = {
    status: status ?? null, status_is_manual: manual ?? false, watched_at: watchedAt ?? null,
  };
  result["rewatch_count"] = pick(
    value(base, "rewatch_count"), value(mine, "rewatch_count"), value(theirs, "rewatch_count"),
    (a, b) => Math.max(Number(a), Number(b)),
  );
  for (const name of ["favorite", "dismissed"]) {
    result[name] = pick(value(base, name), value(mine, name), value(theirs, name), either);
  }
  const conflicts: string[] = [];
  for (const name of ASK_FIELDS) {
    const [before, ours, others] = [value(base, name), value(mine, name), value(theirs, name)];
    result[name] = pick(before, ours, others);
    if (!same(ours, before) && !same(others, before) && !same(ours, others)) conflicts.push(name);
  }
  result["added_at"] = earliest(mine["added_at"] as string | null, theirs["added_at"] as string | null);
  Object.assign(result, otherFields(base, mine, theirs, Object.keys(DEFAULTS.title)));
  return { value: result, conflicts };
}

function mergeEpisode(base: Obj, mine: Obj, theirs: Obj): Merged {
  const group = (side: Obj): Json[] => [value(side, "watched"), value(side, "watched_at")];
  const [watched, watchedAt] = pick(group(base), group(mine), group(theirs), (ours, others) => {
    if (ours[0] !== others[0]) return ours[0] ? ours : others;
    return [ours[0] ?? false, latest(ours[1] as string | null, others[1] as string | null)];
  });
  return {
    value: {
      watched: watched ?? false,
      watched_at: watchedAt ?? null,
      favorite: pick(value(base, "favorite"), value(mine, "favorite"), value(theirs, "favorite"), either),
      ...otherFields(base, mine, theirs, Object.keys(DEFAULTS.episode)),
    },
    conflicts: [],
  };
}

/** Apply both sides' additions and removals; keep the order that changed. */
function members(base: Obj[], mine: Obj[], theirs: Obj[]): Obj[] {
  const [before, ours, others] = [base, mine, theirs].map(
    (side) => new Map(side.map((item) => [String(item["media"]), item])),
  ) as [Map<string, Obj>, Map<string, Obj>, Map<string, Obj>];
  const removed = new Set([...before.keys()].filter((key) => !ours.has(key) || !others.has(key)));
  const unchanged = same([...others.keys()], [...before.keys()]);
  const [first, second] = unchanged ? [ours, others] : [others, ours];
  const result: Obj[] = [];
  for (const media of new Set([...first.keys(), ...second.keys()])) {
    if (removed.has(media)) continue;
    const [a, b] = [ours.get(media), others.get(media)];
    const dates = [a ?? b, b ?? a].map((item) => (item?.["added_at"] as string | null) ?? null);
    result.push({ ...a, ...b, added_at: earliest(dates[0], dates[1]) });
  }
  return result;
}

function collection(base: Obj, mine: Obj, theirs: Obj, ordered: boolean): Merged {
  const items = members(
    (base["items"] as Obj[] | undefined) ?? [], mine["items"] as Obj[], theirs["items"] as Obj[],
  );
  if (!ordered) items.sort((a, b) => (String(a["media"]) < String(b["media"]) ? -1 : 1));
  return {
    value: {
      ...otherFields(base, mine, theirs, ["items", "created_at"]),
      created_at: earliest(mine["created_at"] as string, theirs["created_at"] as string),
      items,
    },
    conflicts: [],
  };
}

/** Combine what this device and the server did since `base`. */
export function merge(kind: Kind, base: Obj | null, mine: Obj | null, theirs: Obj | null): Merged {
  if (kind === "title" || kind === "episode") {
    const [a, b, c] = [base, mine, theirs].map((side) => ({ ...DEFAULTS[kind], ...side })) as [Obj, Obj, Obj];
    const merged = kind === "title" ? mergeTitle(a, b, c) : mergeEpisode(a, b, c);
    if (merged.value && isDefault(kind, merged.value)) return { value: null, conflicts: merged.conflicts };
    return merged;
  }
  if (mine === null || theirs === null) {
    // An edit on one side is worth more than a deletion on the other.
    return { value: pick<Obj | null>(base, mine, theirs, (a, b) => b ?? a), conflicts: [] };
  }
  const before = base ?? {};
  if (kind === "list" || kind === "tag") return collection(before, mine, theirs, kind === "list");
  if (kind === "person") {
    return {
      value: {
        ...otherFields(before, mine, theirs, ["followed_at"]),
        followed_at: earliest(mine["followed_at"] as string, theirs["followed_at"] as string),
      },
      conflicts: [],
    };
  }
  const ids = pick(value(before, "ids"), value(mine, "ids"), value(theirs, "ids"), (ours, others) => {
    const known = new Set(others as string[]);
    return [...(others as string[]), ...(ours as string[]).filter((id) => !known.has(id))];
  });
  return { value: { ...otherFields(before, mine, theirs, ["ids"]), ids }, conflicts: [] };
}
