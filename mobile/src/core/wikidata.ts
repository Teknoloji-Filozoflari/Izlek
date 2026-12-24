/** Download the awards from Wikidata (CC0); the desktop's `services/awards_wikidata.py`. */

import { checkSnapshot, normalizeTitle, SCHEMA, type Award, type Category, type RawRecord, type Snapshot } from "./awards.ts";
import type { MediaKind } from "./records.ts";

const ENDPOINT = "https://query.wikidata.org/sparql";
// Wikimedia asks automated clients to identify themselves; no personal data.
const AGENT = "izlek-awards-snapshot/1.0 (https://github.com/Teknoloji-Filozoflari/izlek)";
const TIMEOUT_MS = 90_000;
const LINK = "wdt:P31|wdt:P279|wdt:P361|wdt:P1027";
export const STEPS = 4;

export type Line = { [name: string]: string };
export type Sparql = (query: string) => Promise<Line[]>;

export class WikidataError extends Error {}
export class CancelledError extends Error {}

const sleep = (ms: number): Promise<void> => new Promise((done) => setTimeout(done, ms));

/** Asks politely again when Wikidata is busy; `stop` ends it at once. */
export function sparqlOver(stop: AbortSignal, wait: (ms: number) => Promise<void> = sleep, retries = 4): Sparql {
  return async (query) => {
    for (let attempt = 0, delay = 5_000; ; attempt += 1, delay *= 2) {
      if (stop.aborted) throw new CancelledError();
      const own = new AbortController();
      const end = () => own.abort();
      stop.addEventListener("abort", end);
      const timer = setTimeout(end, TIMEOUT_MS);
      let pause = delay;
      try {
        const answer = await fetch(ENDPOINT, {
          method: "POST", signal: own.signal,
          headers: { Accept: "application/sparql-results+json", "Content-Type": "application/x-www-form-urlencoded", "User-Agent": AGENT },
          body: `query=${encodeURIComponent(query)}&format=json`,
        });
        const body = await answer.text();
        if (answer.status === 200) return linesOf(body);
        if (![429, 500, 502, 503, 504].includes(answer.status)) throw new WikidataError(`HTTP ${answer.status}`);
        const after = Number(answer.headers.get("retry-after"));
        if (after > 0) pause = Math.min(after, 120) * 1000;
      } catch (error) {
        if (stop.aborted) throw new CancelledError();
        if (error instanceof WikidataError) throw error;
      } finally {
        clearTimeout(timer);
        stop.removeEventListener("abort", end);
      }
      if (attempt >= retries) throw new WikidataError("busy");
      await wait(pause);
    }
  };
}

function linesOf(body: string): Line[] {
  let rows: { [name: string]: { value?: string } }[];
  try {
    rows = (JSON.parse(body) as { results?: { bindings?: typeof rows } }).results?.bindings ?? [];
  } catch {
    throw new WikidataError("json");
  }
  return rows.map((row) => Object.fromEntries(Object.entries(row).map(([name, cell]) => [name, cell.value ?? ""])));
}

const qid = (uri: string | undefined): string => uri?.slice(uri.lastIndexOf("/") + 1) ?? "";
const values = (ids: string[]): string => ids.filter((id) => /^Q\d+$/.test(id)).map((id) => `wd:${id}`).join(" ");
const chunks = <T>(items: T[], size: number): T[][] =>
  Array.from({ length: Math.ceil(items.length / size) }, (_, at) => items.slice(at * size, (at + 1) * size));

const awardsQuery = (titles: string[]): string => `
SELECT ?title ?item WHERE {
  VALUES ?title { ${titles.map((title) => `${JSON.stringify(title)}@en`).join(" ")} }
  ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?title .
}`;
const categoriesQuery = (awards: string[]): string => `
SELECT DISTINCT ?award ?cat ?en ?tr WHERE {
  VALUES ?award { ${values(awards)} }
  ?cat (${LINK})/(${LINK})? ?award .
  FILTER EXISTS { ?winner wdt:P166 ?cat }
  OPTIONAL { ?cat rdfs:label ?en FILTER(LANG(?en) = "en") }
  OPTIONAL { ?cat rdfs:label ?tr FILTER(LANG(?tr) = "tr") }
}`;
const recordsQuery = (categories: string[]): string => `
SELECT ?cat ?subject ?result ?time ?work ?ceremony WHERE {
  VALUES ?cat { ${values(categories)} }
  VALUES (?p ?ps ?result) { (p:P166 ps:P166 "winner") (p:P1411 ps:P1411 "nominee") }
  ?subject ?p ?statement . ?statement ?ps ?cat .
  OPTIONAL { ?statement pq:P585 ?time }
  OPTIONAL { ?statement pq:P1686 ?work }
  OPTIONAL { ?statement pq:P805 ?ceremony }
}`;
const entitiesQuery = (ids: string[]): string => `
SELECT ?item ?en ?tr ?title ?movie ?tv ?human ?when WHERE {
  VALUES ?item { ${values(ids)} }
  OPTIONAL { ?item rdfs:label ?en FILTER(LANG(?en) = "en") }
  OPTIONAL { ?item rdfs:label ?tr FILTER(LANG(?tr) = "tr") }
  OPTIONAL { ?item wdt:P1476 ?title }
  OPTIONAL { ?item wdt:P4947 ?movie }
  OPTIONAL { ?item wdt:P4983 ?tv }
  OPTIONAL { ?item wdt:P585 ?when }
  BIND(EXISTS { ?item wdt:P31 wd:Q5 } AS ?human)
}`;

const GROUP_RULES: [words: string[], group: string][] = [
  [["supporting", "actress"], "supporting_actress"], [["supporting", "actor"], "supporting_actor"], [["actress"], "actress"],
  [["actor"], "actor"], [["performance"], "performance"], [["direct"], "director"], [["screenplay"], "screenplay"],
  [["writing"], "screenplay"], [["international"], "international"], [["foreign"], "international"],
  [["not in the english"], "international"], [["animated"], "animated"], [["documentary"], "documentary"],
  [["limited"], "limited"], [["miniseries"], "limited"], [["series"], "series"],
];
const CRAFT = ["cinematography", "editing", "score", "song", "sound", "visual effects", "production design", "costume", "makeup"];
const PICTURE = [
  "picture", "best film", "palme d'or", "golden lion", "golden bear", "golden orange", "golden boll", "golden shell",
  "outstanding drama series",
];

export function guessGroup(label: string): string {
  const text = label.toLowerCase();
  const rule = GROUP_RULES.find(([words]) => words.every((word) => text.includes(word)));
  if (rule) return rule[1];
  if (CRAFT.some((word) => text.includes(word))) return "craft";
  return PICTURE.some((word) => text.includes(word)) ? "picture" : "other";
}

export function guessMedia(label: string, media: readonly MediaKind[]): MediaKind {
  const text = label.toLowerCase();
  const only = media.length === 1 && media[0] === "tv";
  return only || ["series", "television", " tv ", "miniseries"].some((word) => text.includes(word)) ? "tv" : "movie";
}

/** "Academy Award for Best Picture" as "Best Picture". */
export function shortName(label: string): string {
  const at = label.indexOf(" for ");
  if (at < 0 || !/\b(award|prize|emmy|globe)\b/i.test(label.slice(0, at))) return label;
  const rest = label.slice(at + 5);
  return rest.slice(0, 1).toUpperCase() + rest.slice(1);
}

const slug = (text: string): string => text.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60) || "category";
const yearOf = (value: string | undefined): number => Number(/^\+?(\d{4})/.exec(value ?? "")?.[1] ?? 0);
const dayOf = (value: string | undefined): string => /^\+?(\d{4}-\d\d-\d\d)/.exec(value ?? "")?.[1] ?? "";
const tmdbOf = (value: string | undefined): number | null => (/^\d+$/.test(value ?? "") && Number(value) > 0 ? Number(value) : null);

export function buildSnapshot(
  base: Snapshot, awardIds: { [title: string]: string }, categoryRows: Line[], recordRows: Line[], entityRows: Line[], today: string, since = 0,
): Snapshot {
  const awards = base.awards.map((award): Award => ({ ...award }));
  const awardOf = new Map<string, Award>();
  for (const [title, id] of Object.entries(awardIds)) {
    const award = awards.find((item) => item.wikipedia_en === title);
    if (!award) continue;
    award.wikidata = id;
    awardOf.set(id, award);
  }
  const awardById = new Map(awards.map((award) => [award.id, award]));

  const categories = new Map<string, Category>();
  const categoryOf = new Map<string, Category>();
  for (const row of categoryRows) {
    const award = awardOf.get(qid(row["award"]));
    const id = qid(row["cat"]);
    const label = row["en"] ?? "";
    if (!award || !id || !label || categoryOf.has(id)) continue;
    const key = normalizeTitle(label);
    // Names written by hand win over Wikidata's; the longest match is the closest.
    let [match, longest]: [Category | undefined, number] = [undefined, 0];
    for (const candidate of base.categories) {
      if (candidate.award !== award.id) continue;
      const name = normalizeTitle(candidate.name.en ?? "");
      if (name.length > longest && key.includes(name)) [match, longest] = [candidate, name.length];
    }
    const english = shortName(label);
    const category: Category = match && !categories.has(match.id) ? { ...match, wikidata: id } : {
      id: `${award.id}.${slug(english)}_${id.toLowerCase()}`, award: award.id, name: { tr: row["tr"] || english, en: english },
      media: guessMedia(label, award.media ?? []), group: guessGroup(label), order: 100 + categories.size, wikidata: id,
    };
    categories.set(category.id, category);
    categoryOf.set(id, category);
  }

  const entities = new Map<string, Line>();
  for (const row of entityRows) {
    const id = qid(row["item"]);
    if (!id) continue;
    const merged = entities.get(id) ?? {};
    for (const [name, value] of Object.entries(row)) if (value) merged[name] ??= value;
    entities.set(id, merged);
  }
  const label = (id: string) => {
    const entity = entities.get(id);
    const en = entity?.["en"] || entity?.["title"] || "";
    return { tr: entity?.["tr"] || en, en };
  };

  const records = new Map<string, RawRecord>();
  for (const row of recordRows) {
    const category = categoryOf.get(qid(row["cat"]));
    const award = category && awardById.get(category.award);
    if (!category || !award) continue;
    const subject = qid(row["subject"]);
    const human = entities.get(subject)?.["human"] === "true";
    const work = human ? qid(row["work"]) : subject;
    const title = label(work);
    if (!work || !title.en) continue;
    const ceremony = qid(row["ceremony"]);
    const when = entities.get(ceremony)?.["when"];
    const year = yearOf(row["time"]) || yearOf(when);
    if (!year || year < since) continue;
    const info = entities.get(work);
    const [tv, movie] = [tmdbOf(info?.["tv"]), tmdbOf(info?.["movie"])];
    const media: MediaKind = tv ? "tv" : movie ? "movie" : category.media;
    if (media !== category.media) continue;
    const named = label(ceremony);
    const record: RawRecord = {
      award: award.id, category: category.id, year, date: dayOf(when) || String(year),
      ceremony: named.en ? named : { tr: `${award.name.tr || award.name.en} ${year}`, en: `${award.name.en} ${year}` },
      media, title: { ...title, original: info?.["title"] || title.en }, person: human ? label(subject).en : null,
      result: row["result"] === "nominee" ? "nominee" : "winner", tmdb_id: media === "tv" ? tv : movie,
    };
    const key = [category.id, year, work, record.person ?? ""].join("|");
    const before = records.get(key);
    if (!before || (before.result === "nominee" && record.result === "winner")) records.set(key, record);
  }
  const used = new Set([...records.values()].map((record) => record.category));
  return checkSnapshot({
    schema: SCHEMA, source: "Wikidata (CC0 1.0)", sample: false, generated: today, awards,
    categories: [...categories.values()].filter((row) => used.has(row.id)), records: [...records.values()],
  });
}

export async function fetchSnapshot(
  base: Snapshot, sparql: Sparql, today: string, progress: (step: number) => void, pause: () => Promise<void> = () => sleep(1_000),
): Promise<Snapshot> {
  progress(1);
  const found = await sparql(awardsQuery(base.awards.map((award) => award.wikipedia_en)));
  const awardIds = Object.fromEntries(found.map((row) => [row["title"] ?? "", qid(row["item"])]));
  if (!found.length) throw new WikidataError("no awards");
  const gather = async (ids: string[], size: number, query: (part: string[]) => string, wait: boolean): Promise<Line[]> => {
    const rows: Line[] = [];
    for (const part of chunks([...new Set(ids)].sort(), size)) {
      for (const row of await sparql(query(part))) rows.push(row);
      if (wait) await pause();
    }
    return rows;
  };
  progress(2);
  const categories = await gather(Object.values(awardIds), 5, categoriesQuery, false);
  progress(3);
  const records = await gather(categories.map((row) => qid(row["cat"])), 25, recordsQuery, true);
  progress(4);
  const ids = records.flatMap((row) => [qid(row["subject"]), qid(row["work"]), qid(row["ceremony"])]).filter(Boolean);
  const entities = await gather(ids, 200, entitiesQuery, true);
  const snapshot = buildSnapshot(base, awardIds, categories, records, entities, today);
  if (!snapshot.records.length) throw new WikidataError("no records");
  return snapshot;
}
