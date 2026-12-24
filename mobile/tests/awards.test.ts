/** The award catalogue and its download, with the desktop's own examples. */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, test } from "node:test";

import {
  AwardsCatalog, AwardsDataError, checkSnapshot, EVERYTHING, findCard, normalizeTitle, Watched, type RawRecord, type Snapshot,
} from "../src/core/awards.ts";
import type { Card } from "../src/core/meta.ts";
import {
  buildSnapshot, CancelledError, fetchSnapshot, guessGroup, guessMedia, shortName, sparqlOver, WikidataError, type Line,
} from "../src/core/wikidata.ts";

const read = (): Snapshot => JSON.parse(readFileSync(new URL("../../src/izlek/resources/awards/awards.json", import.meta.url), "utf8")) as Snapshot;
const raw = read();
const catalog = new AwardsCatalog(read());
const WD = "http://www.wikidata.org/entity/";

test("winners are listed newest first and every record has its own id", () => {
  const rows = catalog.query(EVERYTHING);
  assert.ok(rows.length > 20);
  assert.ok(rows.every((row) => row.media === "movie" && row.result === "winner"));
  assert.ok(rows.every((row, at) => at === 0 || (rows[at - 1]?.year ?? 0) >= row.year));
  assert.equal(new Set(catalog.records.map((row) => row.id)).size, raw.records.length);
  const [first] = rows;
  assert.equal(catalog.record(first?.id ?? ""), first);
});

test("award, category, kind, nominees and words narrow the list", () => {
  const oscars = catalog.query({ ...EVERYTHING, award: "oscar" });
  assert.ok(oscars.length > 0 && oscars.every((row) => row.award === "oscar"));
  const pictures = catalog.query({ ...EVERYTHING, category: "group:picture" });
  assert.ok(new Set(pictures.map((row) => row.award)).size > 1);
  assert.ok(pictures.every((row) => catalog.category(row.category)?.group === "picture"));
  const [category] = catalog.categoriesFor("oscar", "movie");
  assert.ok(catalog.query({ ...EVERYTHING, category: category ?? "" }).every((row) => row.category === category));
  assert.ok(catalog.query({ ...EVERYTHING, kind: "festival" }).every((row) => catalog.award(row.award)?.kind === "festival"));
  assert.ok(catalog.query({ ...EVERYTHING, nominees: true }).length > catalog.query(EVERYTHING).length);
  const words = catalog.query({ ...EVERYTHING, text: "  OPPENHEIMER " });
  assert.ok(words.length > 0 && words.length < catalog.query(EVERYTHING).length);
  assert.deepEqual(catalog.query({ ...EVERYTHING, text: "böyle bir film yok" }), []);
  assert.deepEqual(catalog.categoriesFor("", "tv"), ["group:series", "group:limited", "group:actor", "group:actress"]);
});

test("watched titles can be hidden and are never suggested", () => {
  const watched = new Watched();
  watched.add("movie", 872585, "Oppenheimer", "");
  const rows = catalog.query(EVERYTHING);
  assert.ok(rows.some((row) => watched.has(row)));
  assert.ok(!catalog.query({ ...EVERYTHING, hideWatched: true }, watched).some((row) => watched.has(row)));
  const [one, two] = [0, 1].map((round) => catalog.picks(rows, watched, round));
  assert.equal(one?.length, 3);
  assert.ok(![...(one ?? []), ...(two ?? [])].some((row) => watched.has(row)));
  assert.notDeepEqual(one, two);
  assert.deepEqual(catalog.picks([], watched, 0), []);
});

test("a record knows its rivals, its evening and its other awards", () => {
  const film = catalog.query({ ...EVERYTHING, award: "oscar", text: "oppenheimer" }).find((row) => !row.person);
  assert.ok(film);
  const rivals = catalog.nominees(film);
  assert.ok(rivals.includes(film) && rivals.every((row) => row.category === film.category && row.year === film.year));
  assert.ok(catalog.ceremony(film).every((row) => row.category !== film.category && row.result === "winner"));
  assert.ok(catalog.others(film).every((row) => row.id !== film.id && !row.person));
});

test("titles are compared without accents, case and punctuation", () => {
  assert.equal(normalizeTitle("Bir Düşüşün Anatomisi!"), "birdususunanatomisi");
  assert.equal(normalizeTitle("IŞIK"), normalizeTitle("ışık"));
  assert.equal(normalizeTitle("Братья — 2"), "братья2");
  assert.notEqual(normalizeTitle("기생충"), "");
});

test("damaged data is refused", () => {
  const damage: ((data: Snapshot) => void)[] = [
    (data) => { data.schema = 99; },
    (data) => { delete (data as Partial<Snapshot>).records; },
    (data) => { (data.awards[0] as { kind: string }).kind = "sirk"; },
    (data) => { (data.records[0] as RawRecord).category = "yok"; },
    (data) => { (data.records[0] as RawRecord).tmdb_id = -1; },
  ];
  for (const change of damage) {
    const data = read();
    change(data);
    assert.throws(() => checkSnapshot(data), AwardsDataError);
  }
  assert.throws(() => checkSnapshot(null), AwardsDataError);
});

test("a title is only found by an equal name, near the award's year", async () => {
  const card = (id: number, title: string, year: string): Card => ({ id, kind: "movie", title, poster: null, year, vote: 0 });
  const record: RawRecord = {
    award: "oscar", category: "oscar.picture", year: 2024, media: "movie", result: "winner",
    title: { tr: "Zavallılar", en: "Poor Things", original: "Poor Things" },
  };
  const asked: string[] = [];
  const over = (cards: Card[]) => async (words: string) => { asked.push(words); return cards; };
  const both = [card(1, "Poor Things", "1990"), card(2, "Poor Things 2", "2023"), card(3, "Poor Things", "2023")];
  assert.equal((await findCard(record, over(both)))?.id, 3);
  assert.deepEqual(asked, ["Poor Things"]);
  assert.equal((await findCard(record, over(both.slice(0, 2))))?.id, 1);
  assert.equal(await findCard(record, over([card(5, "Something Else", "2023")])), null);
});

test("Wikidata's names are sorted into the app's groups", () => {
  assert.equal(shortName("Academy Award for Best Picture"), "Best Picture");
  assert.equal(shortName("Silver Bear for Best Director"), "Silver Bear for Best Director");
  assert.equal(guessGroup("Academy Award for Best Supporting Actress"), "supporting_actress");
  assert.equal(guessGroup("Volpi Cup for Best Actor"), "actor");
  assert.equal(guessGroup("Golden Lion"), "picture");
  assert.equal(guessGroup("Academy Award for Best Cinematography"), "craft");
  assert.equal(guessGroup("Primetime Emmy Award for Outstanding Limited Series"), "limited");
  assert.equal(guessMedia("Golden Globe Award for Best Television Series", ["movie", "tv"]), "tv");
  assert.equal(guessMedia("Palme d'Or", ["movie"]), "movie");
});

test("Wikidata's rows become a valid catalogue", () => {
  const time = "2024-01-01T00:00:00Z";
  const snapshot = buildSnapshot(raw, { "Academy Awards": "Q19020", "Cannes Film Festival": "Q42369" }, [
    { award: `${WD}Q19020`, cat: `${WD}Q102427`, en: "Academy Award for Best Picture", tr: "En İyi Film Oscarı" },
    { award: `${WD}Q19020`, cat: `${WD}Q103916`, en: "Academy Award for Best Actor" },
    { award: `${WD}Q42369`, cat: `${WD}Q179808`, en: "Palme d'Or" },
    { award: `${WD}Q1`, cat: `${WD}Q2`, en: "Unrelated" },
  ], [
    { cat: `${WD}Q102427`, subject: `${WD}Q10`, result: "nominee", time },
    { cat: `${WD}Q102427`, subject: `${WD}Q10`, result: "winner", time, ceremony: `${WD}Q99` },
    { cat: `${WD}Q102427`, subject: `${WD}Q11`, result: "nominee", time },
    { cat: `${WD}Q103916`, subject: `${WD}Q20`, result: "winner", time, work: `${WD}Q10` },
    { cat: `${WD}Q103916`, subject: `${WD}Q21`, result: "winner", time },
    { cat: `${WD}Q179808`, subject: `${WD}Q12`, result: "winner", time: "1960-01-01T00:00:00Z" },
  ], [
    { item: `${WD}Q10`, en: "Oppenheimer", title: "Oppenheimer", movie: "872585" },
    { item: `${WD}Q11`, en: "Barbie", tr: "Barbie" },
    { item: `${WD}Q12`, en: "La Dolce Vita", title: "La dolce vita" },
    { item: `${WD}Q20`, en: "Cillian Murphy", human: "true" },
    { item: `${WD}Q21`, en: "Somebody", human: "true" },
    { item: `${WD}Q99`, en: "96th Academy Awards", tr: "96. Akademi Ödülleri", when: "2024-03-10T00:00:00Z" },
  ], "2026-12-15", 1990);
  assert.equal(snapshot.sample, false);
  assert.deepEqual(snapshot.categories.map((row) => row.id).sort(), ["oscar.best_actor", "oscar.best_picture"]);
  assert.equal(snapshot.records.length, 3);
  const winner = snapshot.records.find((row) => row.category === "oscar.best_picture" && row.result === "winner");
  assert.equal(winner?.tmdb_id, 872585);
  assert.equal(winner?.date, "2024-03-10");
  assert.equal(winner?.ceremony?.tr, "96. Akademi Ödülleri");
  assert.equal(snapshot.records.find((row) => row.title.en === "Barbie")?.date, "2024");
  const actor = snapshot.records.find((row) => row.category === "oscar.best_actor");
  assert.equal(actor?.person, "Cillian Murphy");
  assert.equal(actor?.title.original, "Oppenheimer");
});

function sparql(records = true): (query: string) => Promise<Line[]> {
  return async (query) => {
    if (query.includes("schema:about")) return [{ title: "Academy Awards", item: `${WD}Q19020` }];
    if (query.includes("FILTER EXISTS")) return [{ award: `${WD}Q19020`, cat: `${WD}Q102427`, en: "Academy Award for Best Picture" }];
    if (query.includes("pq:P585")) return records ? [{ cat: `${WD}Q102427`, subject: `${WD}Q10`, result: "winner", time: "2024-01-01T00:00:00Z" }] : [];
    return [{ item: `${WD}Q10`, en: "Oppenheimer", title: "Oppenheimer", movie: "872585" }];
  };
}

test("the download goes through four steps and refuses an empty answer", async () => {
  const steps: number[] = [];
  const pause = async () => {};
  const snapshot = await fetchSnapshot(raw, sparql(), "2026-12-23", (step) => steps.push(step), pause);
  assert.deepEqual(steps, [1, 2, 3, 4]);
  assert.equal(new AwardsCatalog(snapshot).query({ ...EVERYTHING, award: "oscar" })[0]?.tmdb_id, 872585);
  await assert.rejects(fetchSnapshot(raw, sparql(false), "2026-12-23", () => {}, pause), WikidataError);
});

const realFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = realFetch; });

test("a busy Wikidata is asked again, politely, and the user can stop", async () => {
  const waits: number[] = [];
  const answers = [new Response("", { status: 429, headers: { "retry-after": "7" } }), new Response("", { status: 503 }),
    new Response(JSON.stringify({ results: { bindings: [{ item: { value: "Q1" } }] } }))];
  let agent = "";
  globalThis.fetch = (async (_: string, init: RequestInit) => {
    agent = (init.headers as { [name: string]: string })["User-Agent"] ?? "";
    return answers.shift();
  }) as unknown as typeof fetch;
  const wait = async (ms: number) => { waits.push(ms); };
  assert.deepEqual(await sparqlOver(new AbortController().signal, wait)("q"), [{ item: "Q1" }]);
  assert.deepEqual(waits, [7_000, 10_000]);
  assert.match(agent, /^izlek-awards-snapshot/);

  globalThis.fetch = (async () => new Response("", { status: 400 })) as typeof fetch;
  await assert.rejects(sparqlOver(new AbortController().signal, wait)("q"), WikidataError);
  globalThis.fetch = (async () => { throw new TypeError("offline"); }) as typeof fetch;
  await assert.rejects(sparqlOver(new AbortController().signal, wait, 1)("q"), WikidataError);
  const stopped = new AbortController();
  stopped.abort();
  await assert.rejects(sparqlOver(stopped.signal, wait)("q"), CancelledError);
});
