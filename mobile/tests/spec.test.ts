/** The rules shared with the desktop, on the samples both run. */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { importBackup, readBackup } from "../src/core/backup.ts";
import { same, type Obj } from "../src/core/json.ts";
import { setEpisode } from "../src/core/library.ts";
import { DEFAULTS, merge, type Kind } from "../src/core/merge.ts";
import { emptyMeta, type Meta } from "../src/core/meta.ts";
import { titleOf } from "../src/core/records.ts";
import { parseAddress, ServerError } from "../src/core/server.ts";
import { continueWatching, upcoming } from "../src/core/shows.ts";
import { MemoryDisk, Store } from "../src/core/store.ts";

const spec = <T>(name: string): T[] =>
  JSON.parse(readFileSync(new URL(`../../sync-spec/${name}.json`, import.meta.url), "utf8")) as T[];

type MergeCase = {
  name: string; kind: Kind; base: Obj | null; mine: Obj | null; theirs: Obj | null; value: Obj | null; conflicts: string[];
};
for (const item of spec<MergeCase>("merge")) {
  test(`merge: ${item.name}`, () => {
    const full = (value: Obj | null): Obj | null =>
      value && (item.kind === "title" || item.kind === "episode") ? { ...DEFAULTS[item.kind], ...value } : value;
    const merged = merge(item.kind, item.base, item.mine, item.theirs);
    assert.deepEqual(merged.value, full(item.value));
    assert.deepEqual([...merged.conflicts].sort(), [...item.conflicts].sort());
  });
}

test("addresses", () => {
  for (const { typed, origin } of spec<{ typed: string; origin: string | null }>("address")) {
    if (origin !== null) assert.equal(parseAddress(typed), origin, typed);
    else assert.throws(() => parseAddress(typed), (error) => error instanceof ServerError && error.code === "address", typed);
  }
});

type Row = (number | string | boolean)[];
type ShowCase = {
  name: string;
  shows: {
    id: number; detail?: boolean; state?: string; next?: [number, number, number];
    seasons: { number: number; count: number; episodes: [number, number][] }[];
  }[];
  records: { [key: string]: Obj };
  action?: { show: number; season: number; episode: number; watched: boolean };
  status: { [id: string]: string | null };
  continue: Row[];
  upcoming: Row[];
  announced: Row[];
};
/** A calendar day some days from today, as the phone sees it. */
function day(offset: number): string {
  const now = new Date();
  const moved = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate() + offset));
  return moved.toISOString().slice(0, 10);
}
for (const item of spec<ShowCase>("shows")) {
  test(`shows: ${item.name}`, () => {
    const store = new Store(new MemoryDisk());
    store.write((tx) => {
      for (const show of item.shows) {
        const meta: Meta = {
          ...emptyMeta(`Dizi ${show.id}`),
          full: show.detail !== false,
          state: show.state ?? "",
          seasons: show.seasons.map((season) => ({
            ...season, name: "", episodes: season.episodes.map(([number, air]) => [number, "", day(air), null]),
          })),
          next: show.next ? { season: show.next[0], episode: show.next[1], air: day(show.next[2]), name: "" } : null,
        };
        tx.set("meta", `tv:${show.id}`, meta);
      }
      for (const [key, value] of Object.entries(item.records)) {
        tx.set("record", key, { ...DEFAULTS[key.startsWith("title:") ? "title" : "episode"], ...value });
      }
    });
    const { action } = item;
    if (action) store.write((tx) => setEpisode(tx, action.show, action.season, action.episode, action.watched));
    for (const [id, status] of Object.entries(item.status)) assert.equal(titleOf(store, `tv:${id}`).status, status);
    const next = continueWatching(store).sort((a, b) => a.id - b.id);
    assert.deepEqual(next.map((n) => [n.id, n.season, n.episode, n.watched, n.aired]), item.continue);
    const { episodes, announced } = upcoming(store);
    assert.deepEqual(
      episodes.map((e) => [e.id, e.season, e.episode, e.days, e.premiere, e.finale, e.behind]), item.upcoming,
    );
    assert.deepEqual(announced.map((a) => [a.id, a.season]), item.announced);
  });
}

type BackupCase = { name: string; before: { [key: string]: Obj }; file: Obj; after: { [key: string]: Obj } | null };
/** New lists get a random identity, so the samples name them. */
function named(store: Store): Obj {
  const records = store.entries<Obj>("record");
  const names = new Map(
    records.filter(([key]) => /^(list|tag):/.test(key)).map(([key, value]) => [key.split(":")[1] ?? "", String(value["name"])]),
  );
  return Object.fromEntries(records.map(([key, value]) => {
    const [kind = "", id = ""] = key.split(":");
    if (kind === "list" || kind === "tag") return [`${kind}:${names.get(id)}`, value];
    if (key === "order:lists") return [key, { ids: (value["ids"] as string[]).map((one) => names.get(one) ?? one) }];
    return [key, value];
  }));
}
for (const item of spec<BackupCase>("backup")) {
  test(`backup: ${item.name}`, () => {
    const store = new Store(new MemoryDisk());
    store.write((tx) => {
      for (const [key, value] of Object.entries(item.before)) {
        tx.set("record", key, value);
        if (key.startsWith("title:")) tx.set("stamp", key.slice(6), "2026-05-01T00:00:00.000000Z");
      }
    });
    const load = () => store.write((tx) => importBackup(tx, readBackup(JSON.stringify(item.file))));
    if (item.after === null) {
      assert.throws(load);
      assert.ok(same(named(store), item.before));
    } else {
      load();
      assert.deepEqual(named(store), item.after);
      load();
      assert.deepEqual(named(store), item.after, "importing twice changes nothing");
    }
  });
}
