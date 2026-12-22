/** The session with a TMDb and a server that answer from memory. */

import assert from "node:assert/strict";
import { afterEach, test, type TestContext } from "node:test";

import type { Json, Obj } from "../src/core/json.ts";
import { setFavorite, setStatus } from "../src/core/library.ts";
import { metaOf } from "../src/core/meta.ts";
import { titleOf } from "../src/core/records.ts";
import { continueWatching } from "../src/core/shows.ts";
import { MemoryDisk, Store } from "../src/core/store.ts";
import { Session, type Copies, type Secrets } from "../src/app/session.ts";

type Handler = (url: URL, init: RequestInit) => [status: number, body: Json] | null;
let handler: Handler = () => null;
let asked: string[] = [];
globalThis.fetch = (async (input: string, init: RequestInit = {}) => {
  const url = new URL(input);
  asked.push(url.pathname);
  const answer = handler(url, init);
  if (!answer) throw new TypeError("Network request failed");
  return new Response(answer[0] === 204 ? null : JSON.stringify(answer[1]), { status: answer[0] });
}) as typeof fetch;
afterEach(() => {
  handler = () => null;
  asked = [];
});

const show = (seasons: number, extra: Obj = {}): Obj => ({
  id: 7, original_name: "Dark", name: "Karanlık", status: "Ended", first_air_date: "2017-12-01", genres: [{ id: 18, name: "Dram" }],
  seasons: Array.from({ length: seasons }, (_, at) => ({ id: at, season_number: at + 1, episode_count: 2, name: `S${at + 1}` })),
  ...extra,
});
const season = (): Obj => ({
  episodes: [1, 2].map((number) => ({ id: number, episode_number: number, name: `B${number}`, air_date: `2018-01-0${number}`, runtime: 50 })),
});
/** Seasons are only sent when they are asked for, at most twenty parts at once. */
function tmdb(seasons = 2): Handler {
  return (url) => {
    if (url.pathname === "/3/authentication") return [200, { success: true }];
    if (url.pathname !== "/3/tv/7") return [404, {}];
    const parts = (url.searchParams.get("append_to_response") ?? "").split(",");
    assert.ok(parts.length <= 20);
    const found = parts.filter((part) => part.startsWith("season/") && Number(part.slice(7)) >= 1 && Number(part.slice(7)) <= seasons);
    return [200, show(seasons, Object.fromEntries(found.map((part) => [part, season()])))];
  };
}

function open(t: TestContext, { secrets = {}, copyFails = false }: { secrets?: { [name: string]: string }; copyFails?: boolean } = {}) {
  const saved = new Map(Object.entries(secrets));
  const files = new Map<string, string>();
  const store: Secrets = {
    get: async (name) => saved.get(name) ?? null,
    set: async (name, value) => void (value === null ? saved.delete(name) : saved.set(name, value)),
  };
  const copies: Copies = {
    list: () => [...files.keys()].map((name) => ({ name, made: name })),
    read: async (name) => files.get(name) ?? "",
    write: (name, text) => {
      if (copyFails) throw new Error("yer yok");
      files.set(name, text);
    },
    remove: (name) => void files.delete(name),
  };
  const session = new Session({
    store: new Store(new MemoryDisk()), secrets: store, copies, version: "1.5.0", deviceName: "Telefon", region: "TR",
    tmdbLanguage: () => "tr-TR",
  });
  t.after(() => session.background());
  return { session, saved, files };
}

const settled = () => new Promise((done) => setTimeout(done, 20));

test("the library works without a token and without a network", async (t) => {
  const { session } = open(t);
  await session.foreground();
  session.add({ id: 1, kind: "movie", title: "Film", poster: null, year: "1999", vote: 8 }, "PLANNED");
  await settled();
  assert.equal(titleOf(session.store, "movie:1").status, "PLANNED");
  assert.equal(session.status.token, "none");
  assert.deepEqual(asked, []);
});

test("a token is saved only after TMDb accepted it", async (t) => {
  const { session, saved } = open(t);
  await session.foreground();
  handler = () => [401, { success: false }];
  assert.equal(await session.setToken("yanlis"), "token");
  handler = () => null;
  assert.equal(await session.setToken("yapıştırılan yanlış metin"), "token");
  assert.equal(await session.setToken("dogru"), "network");
  assert.equal(saved.has("tmdb"), false);
  handler = tmdb();
  assert.equal(await session.setToken(" dogru \n"), null);
  assert.equal(saved.get("tmdb"), "dogru");
});

test("an added show gets all of its episodes, also past twenty seasons", async (t) => {
  handler = tmdb(30);
  const { session } = open(t, { secrets: { tmdb: "x" } });
  await session.foreground();
  session.add({ id: 7, kind: "tv", title: "Dark", poster: null, year: "", vote: 0 }, "WATCHING");
  await settled();
  const meta = metaOf(session.store, "tv:7");
  assert.equal(meta?.seasons.filter((item) => item.episodes.length === 2).length, 30);
  assert.deepEqual(continueWatching(session.store).map((item) => [item.id, item.season, item.episode, item.aired]), [[7, 1, 1, 60]]);
  assert.equal(session.status.fill, null);
});

test("a season is marked after reading its episodes, and not at all when that fails", async (t) => {
  const { session } = open(t, { secrets: { tmdb: "x" } });
  await session.foreground();
  await session.markSeason(7, 1, true);
  assert.equal(session.store.entries("record").length, 0);
  assert.equal(session.status.notice?.key, "phone.episodes_missing");
  handler = tmdb();
  await session.markSeason(7, null, true);
  assert.equal(titleOf(session.store, "tv:7").status, "WATCHED");
});

test("a refused token stops asking TMDb", async (t) => {
  handler = () => [401, {}];
  const { session } = open(t, { secrets: { tmdb: "eski" } });
  await session.foreground();
  session.edit((tx) => setFavorite(tx, "movie:1", true));
  await settled();
  assert.equal(session.status.token, "refused");
  const before = asked.length;
  session.edit((tx) => setFavorite(tx, "movie:2", true));
  await settled();
  assert.equal(asked.length, before);
});

function server({ password = "gizli", accept = true } = {}): { answer: Handler; pushed: Obj[]; signedOut: boolean } {
  const state = {
    pushed: [] as Obj[],
    signedOut: false,
    answer: ((url, init) => {
      const body = init.body ? (JSON.parse(String(init.body)) as Obj) : {};
      if (url.pathname === "/api/v1/info") return [200, { app: "izlek-server", protocol: 1 }];
      if (url.pathname === "/api/v1/devices" && init.method === "POST") {
        return body["password"] === password ? [201, { token: "anahtar" }] : [401, { code: "password" }];
      }
      if (state.signedOut) return [401, { code: "signed_out" }];
      if (url.pathname.startsWith("/api/v1/devices")) {
        return init.method === "DELETE" ? [204, null] : [200, { devices: [{ id: "1", name: "Telefon", last_seen_at: null, current: true }] }];
      }
      if (body["library_id"] !== "k") return [200, { library_id: "k", cursor: 0, accepted: {}, records: [], more: false }];
      const changes = body["changes"] as Obj[];
      state.pushed.push(...changes);
      const accepted = Object.fromEntries(changes.map((change, at) => [String(change["key"]), state.pushed.length + at]));
      return [200, { library_id: "k", cursor: 0, accepted: accept ? accepted : {}, records: [], more: false }];
    }) as Handler,
  };
  return state;
}

test("linking copies the library, keeps no password and sends everything", async (t) => {
  const fake = server();
  handler = fake.answer;
  const { session, saved, files } = open(t);
  await session.foreground();
  session.edit((tx) => setStatus(tx, "movie:1", "WATCHED"));
  assert.equal(await session.connect("192.168.1.5", "yanlış"), false);
  assert.equal(session.status.server.problem, "password");
  assert.equal(await session.connect("192.168.1.5", "gizli"), true);
  assert.equal(files.size, 1);
  assert.deepEqual(fake.pushed.map((change) => change["key"]), ["title:movie:1"]);
  assert.ok(!saved.get("server")?.includes("gizli"));
  assert.ok(session.lastSync());

  session.edit((tx) => setFavorite(tx, "movie:1", true));
  assert.equal(session.waiting(), 1);
  await session.background();
  assert.equal(session.waiting(), 0, "a change is sent when the app is left");

  await session.disconnect();
  assert.equal(saved.has("server"), false);
  assert.equal(session.lastSync(), null);
  assert.equal(titleOf(session.store, "movie:1").status, "WATCHED");
});

test("a server that answers again is used at once", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: Date.now() });
  const flush = async () => {
    for (let at = 0; at < 50; at += 1) await Promise.resolve().then(() => new Promise((done) => setImmediate(done)));
  };
  const fake = server();
  handler = fake.answer;
  const { session } = open(t);
  await session.foreground();
  await session.connect("sunucu", "gizli");
  handler = () => null;
  session.edit((tx) => setFavorite(tx, "movie:1", true));
  for (let at = 0; at < 6; at += 1) {
    t.mock.timers.tick(300_000);
    await flush();
  }
  assert.equal(session.status.server.problem, "unreachable");
  handler = fake.answer;
  await session.devices();
  t.mock.timers.tick(1_000);
  await flush();
  assert.deepEqual([session.status.server.problem, session.waiting()], [null, 0]);
});

test("without a copy the first link is given up", async (t) => {
  handler = server().answer;
  const { session, saved } = open(t, { copyFails: true });
  await session.foreground();
  session.edit((tx) => setFavorite(tx, "movie:1", true));
  assert.equal(await session.connect("sunucu", "gizli"), false);
  assert.deepEqual([session.status.server.address, session.status.server.problem], [null, "backup"]);
  assert.equal(saved.has("server"), false);
});

test("a removed device asks for the password instead of trying again", async (t) => {
  const fake = server();
  handler = fake.answer;
  const { session } = open(t);
  await session.foreground();
  await session.connect("sunucu", "gizli");
  fake.signedOut = true;
  await session.sync();
  assert.equal(session.status.server.needsPassword, true);
  const before = asked.length;
  await session.sync();
  assert.equal(asked.length, before);
  fake.signedOut = false;
  assert.equal(await session.connect("sunucu", "gizli"), true);
  assert.equal(session.status.server.needsPassword, false);
});

test("a broken file is refused before the user is asked", async (t) => {
  const { session, files } = open(t);
  await session.foreground();
  session.edit((tx) => setFavorite(tx, "movie:1", true));
  const text = session.exportText();
  assert.throws(() => session.inspect(text.replace('"dismissed": false', '"dismissed": 3')));
  assert.throws(() => session.inspect("tt123,csv"));
  const { document, summary } = session.inspect(text);
  assert.equal(summary.movies, 1);
  assert.equal(files.size, 0);
  assert.equal(session.restore(document), true);
  assert.equal(files.size, 1);
});
