/** Two phones and a small server in memory; the real one is in phone_smoke.py. */

import assert from "node:assert/strict";
import { test } from "node:test";

import { backupText, importBackup, readBackup } from "../src/core/backup.ts";
import { BackupFailedError, MassDeletionError, openConflicts, resolveConflict, SyncEngine, waitingCount } from "../src/core/engine.ts";
import { same, type Obj } from "../src/core/json.ts";
import {
  allLists, createList, deleteList, setEpisode, setFavorite, setInList, setNote, setRating, setStatus,
} from "../src/core/library.ts";
import { emptyMeta } from "../src/core/meta.ts";
import { titleOf } from "../src/core/records.ts";
import type { SyncRequest, SyncResponse, Transport } from "../src/core/server.ts";
import { MemoryDisk, Store, type Tx } from "../src/core/store.ts";

class Server implements Transport {
  id = "kutuphane-1";
  records = new Map<string, { value: Obj | null; version: number }>();
  sequence = 0;
  loseNextAnswer = false;
  beforePush: (() => void) | null = null;

  put(key: string, value: Obj | null): void {
    this.records.set(key, { value, version: (this.sequence += 1) });
  }

  async exchange(request: SyncRequest): Promise<SyncResponse> {
    const answer = { libraryId: this.id, cursor: request.cursor, accepted: new Map<string, number>(), records: [], more: false };
    if (request.libraryId !== this.id) return { ...answer, cursor: 0 };
    if (request.changes.length) {
      this.beforePush?.();
      this.beforePush = null;
      for (const change of request.changes) {
        const saved = this.records.get(change.key);
        if (saved && same(saved.value, change.value)) answer.accepted.set(change.key, saved.version);
        else if ((saved?.version ?? 0) === change.base_version) {
          this.put(change.key, structuredClone(change.value));
          answer.accepted.set(change.key, this.sequence);
        }
      }
      if (this.loseNextAnswer) {
        this.loseNextAnswer = false;
        throw new Error("yanıt kayboldu");
      }
      return answer;
    }
    const news = [...this.records].filter(([, row]) => row.version > request.cursor).sort((a, b) => a[1].version - b[1].version);
    const page = news.slice(0, 7);
    return {
      ...answer, cursor: page.at(-1)?.[1].version ?? request.cursor, more: news.length > page.length,
      records: page.map(([key, row]) => ({ key, ...structuredClone(row) })),
    };
  }
}

class Phone {
  store = new Store(new MemoryDisk());
  backups = 0;
  engine: SyncEngine;

  constructor(server: Transport) {
    this.engine = new SyncEngine(this.store, server, async () => void (this.backups += 1));
  }

  edit(work: (tx: Tx) => void): this {
    this.store.write(work);
    return this;
  }

  records(): Obj {
    return Object.fromEntries(this.store.entries<Obj>("record"));
  }
}

async function pair() {
  const server = new Server();
  const [a, b] = [new Phone(server), new Phone(server)];
  a.edit((tx) => setStatus(tx, "movie:1", "WATCHING"));
  await a.engine.sync();
  await b.engine.sync();
  return { server, a, b };
}

test("the first link joins both libraries after a backup", async () => {
  const { a, b } = await pair();
  assert.deepEqual([a.backups, b.backups], [1, 1]);
  assert.deepEqual(b.records(), a.records());
  await b.engine.sync();
  assert.equal(b.backups, 1);
  assert.equal(waitingCount(b.store), 0);
});

test("nothing is joined when the backup fails", async () => {
  const server = new Server();
  server.put("title:movie:9", { ...titleOf(new Store(new MemoryDisk()), "movie:9"), favorite: true });
  const store = new Store(new MemoryDisk());
  const engine = new SyncEngine(store, server, async () => { throw new Error("yer yok"); });
  await assert.rejects(engine.sync(), BackupFailedError);
  assert.deepEqual(store.entries("record"), []);
  assert.equal(server.sequence, 1);
});

test("an edit made while a request is on its way is not lost", async () => {
  const { server, a, b } = await pair();
  a.edit((tx) => setNote(tx, "movie:1", "ilk"));
  server.beforePush = () => a.edit((tx) => { setNote(tx, "movie:1", "ikinci"); setFavorite(tx, "movie:2", true); });
  await a.engine.sync();
  await b.engine.sync();
  assert.equal(titleOf(b.store, "movie:1").note, "ikinci");
  assert.equal(titleOf(b.store, "movie:2").favorite, true);
});

test("a lost answer is no conflict", async () => {
  const { server, a } = await pair();
  a.edit((tx) => setRating(tx, "movie:1", 8));
  server.loseNextAnswer = true;
  await assert.rejects(a.engine.sync());
  a.edit((tx) => setRating(tx, "movie:1", 9));
  await a.engine.sync();
  assert.deepEqual(openConflicts(a.store), []);
  assert.equal(server.records.get("title:movie:1")?.value?.["rating"], 9);
});

test("two notes wait for a choice and everything else goes on", async () => {
  for (const keep of ["local", "server"] as const) {
    const { a, b } = await pair();
    a.edit((tx) => setNote(tx, "movie:1", "a'nın notu"));
    b.edit((tx) => { setNote(tx, "movie:1", "b'nin notu"); setFavorite(tx, "movie:1", true); });
    await a.engine.sync();
    await b.engine.sync();
    const [open] = openConflicts(b.store);
    assert.ok(open);
    assert.deepEqual([open.local, open.server], ["b'nin notu", "a'nın notu"]);
    assert.equal(titleOf(b.store, "movie:1").note, "b'nin notu", "the own note stays visible");
    await a.engine.sync();
    assert.deepEqual([titleOf(a.store, "movie:1").note, titleOf(a.store, "movie:1").favorite], ["a'nın notu", true]);
    b.edit((tx) => resolveConflict(tx, open, keep));
    await b.engine.sync();
    await a.engine.sync();
    const expected = keep === "local" ? "b'nin notu" : "a'nın notu";
    assert.deepEqual([titleOf(a.store, "movie:1").note, titleOf(b.store, "movie:1").note], [expected, expected]);
    assert.deepEqual(openConflicts(b.store), []);
  }
});

test("many deletions wait for approval in both directions", async () => {
  const server = new Server();
  const [a, b] = [new Phone(server), new Phone(server)];
  a.edit((tx) => { for (let id = 1; id <= 40; id += 1) setFavorite(tx, `movie:${id}`, true); });
  await a.engine.sync();
  await b.engine.sync();
  a.edit((tx) => { for (let id = 1; id <= 30; id += 1) setFavorite(tx, `movie:${id}`, false); });
  await assert.rejects(a.engine.sync(), (error) => error instanceof MassDeletionError && error.onServer && error.count === 30);
  assert.equal([...server.records.values()].filter((row) => row.value).length, 40);
  await a.engine.sync(true);
  await assert.rejects(b.engine.sync(), (error) => error instanceof MassDeletionError && !error.onServer);
  assert.equal(b.store.entries("record").length, 40);
  await b.engine.sync(true);
  assert.equal(b.store.entries("record").length, 10);
});

test("another server is joined, not obeyed", async () => {
  const { server, a } = await pair();
  server.id = "kutuphane-2";
  server.records.clear();
  await a.engine.sync();
  assert.equal(a.backups, 2);
  assert.equal(titleOf(a.store, "movie:1").status, "WATCHING");
  assert.equal(server.records.get("title:movie:1")?.value?.["status"], "WATCHING");
});

test("lists made with one name on two phones become one", async () => {
  const { a, b } = await pair();
  a.edit((tx) => setInList(tx, createList(tx, "Yaz"), "movie:1", true));
  b.edit((tx) => setInList(tx, createList(tx, "YAZ"), "movie:2", true));
  for (const phone of [a, b, a, b]) await phone.engine.sync();
  assert.deepEqual(a.records(), b.records());
  const lists = allLists(a.store);
  assert.equal(lists.length, 1);
  assert.deepEqual(lists[0]?.list.items.map((item) => item.media).sort(), ["movie:1", "movie:2"]);
  a.edit((tx) => deleteList(tx, lists[0]?.id ?? ""));
  await a.engine.sync();
  await b.engine.sync();
  assert.deepEqual(allLists(b.store), []);
});

test("kinds and fields of a newer İzlek survive", async () => {
  const { server, a } = await pair();
  server.put("mystery:1", { x: 1 });
  server.put("title:movie:1", { ...server.records.get("title:movie:1")?.value, mood: "sakin" });
  await a.engine.sync();
  a.edit((tx) => setStatus(tx, "movie:1", null));
  await a.engine.sync();
  assert.equal(server.records.get("title:movie:1")?.value?.["mood"], "sakin");
  assert.deepEqual(server.records.get("mystery:1")?.value, { x: 1 });
});

test("a broken record stops the sync without changing the library", async () => {
  const { server, a } = await pair();
  const before = a.records();
  server.put("title:movie:1", { ...server.records.get("title:movie:1")?.value, rating: 99 });
  await assert.rejects(a.engine.sync(), /rating/);
  assert.deepEqual(a.records(), before);
});

test("a backup brings the whole library to an empty phone", () => {
  const a = new Phone(new Server());
  a.edit((tx) => {
    tx.set("meta", "tv:5", {
      ...emptyMeta("Dizi"), full: true,
      seasons: [{ number: 1, count: 2, name: "", episodes: [[1, "Bir", "2020-01-01", 40], [2, "İki", "2020-01-08", 40]] }],
    });
    setEpisode(tx, 5, 1, 1, true);
    setEpisode(tx, 7, 2, 3, true);
    setRating(tx, "movie:1", 7);
    setNote(tx, "movie:1", "güzel\nfilm");
    setInList(tx, createList(tx, "Yaz"), "movie:8", true);
  });
  const text = backupText(a.store, "1.5.0");
  const b = new Phone(new Server());
  b.edit((tx) => importBackup(tx, readBackup(text)));
  const plain = (phone: Phone) => Object.fromEntries(Object.entries(phone.records()).filter(([key]) => !/list/.test(key)));
  assert.deepEqual(plain(b), plain(a));
  assert.deepEqual(allLists(b.store).map((row) => row.list), allLists(a.store).map((row) => row.list));
  assert.equal(b.store.get<Obj>("meta", "tv:5")?.["title"], "Dizi");
});
