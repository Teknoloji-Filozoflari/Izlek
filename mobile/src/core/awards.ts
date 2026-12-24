/** The desktop's award catalogue (`services/awards.py`): same data, same rules. */

import type { MediaKind } from "./records.ts";
import type { Card } from "./meta.ts";

export const SCHEMA = 1;
export const AWARD_KINDS = ["festival", "academy", "critics", "guild", "audience", "other"] as const;
export const GROUPS = [
  "picture", "director", "actor", "actress", "supporting_actor", "supporting_actress", "performance", "screenplay",
  "international", "animated", "documentary", "series", "limited", "craft", "other",
] as const;
/** Offered when no single award is chosen. */
const GENERIC: { [kind in MediaKind]: string[] } = {
  movie: ["picture", "director", "actor", "actress", "international"],
  tv: ["series", "limited", "actor", "actress"],
};
export const GROUP_PREFIX = "group:";

export type Label = { tr?: string; en?: string; original?: string };
export type Award = {
  id: string; wikipedia_en: string; name: Label; country?: string | null; kind: string; featured?: boolean;
  first_year?: number; media?: MediaKind[]; schedule?: Label; note?: Label; wikidata?: string;
};
export type Category = { id: string; award: string; name: Label; media: MediaKind; group: string; order?: number; wikidata?: string };
export type RawRecord = {
  award: string; category: string; year: number; date?: string; ceremony?: Label; media: MediaKind; title: Label;
  person?: string | null; result: "winner" | "nominee"; tmdb_id?: number | null;
};
export type AwardRecord = RawRecord & { id: string };
export type Snapshot = {
  schema: number; source?: string; sample?: boolean; generated?: string;
  awards: Award[]; categories: Category[]; records: RawRecord[];
};

export class AwardsDataError extends Error {}

export function localized(value: Label | undefined | null, locale: string): string {
  return (value as { [code: string]: string } | undefined)?.[locale] || value?.en || value?.tr || "";
}

const known = new Map<string, string>();

/** Key for comparing titles without accents, case and punctuation; kept, as a phone needs long for thousands. */
export function normalizeTitle(text: string): string {
  let key = known.get(text);
  if (key === undefined) known.set(text, (key = plain(text)));
  return key;
}

function plain(text: string): string {
  if (/^[\x20-\x7e]*$/.test(text)) return text.toLowerCase().replace(/[^a-z0-9]/g, "");
  return text.replace(/ı/g, "i").normalize("NFKD").toLowerCase().replace(/ß/g, "ss")
    .replace(/[\u0000-\u002f\u003a-\u0060\u007b-\u00a9\u00ab-\u00b1\u00b4\u00b6-\u00b8\u00bb\u00bf\u00d7\u00f7\u02b0-\u036f\u2000-\u206f\u20a0-\u20ff\u2190-\u2bff\u3000-\u3004\u3008-\u3020\u3099-\u309c\u30a0\u30fb]/g, "");
}

const EUROPE = "AT BE CH CZ DE DK ES FI FR GB GR HU IE IS IT NL NO PL PT RO SE".split(" ");

export function regionOf(country: string | null | undefined): string {
  if (!country) return "international";
  if (["US", "CA", "MX"].includes(country)) return "north_america";
  if (country === "TR") return "turkey";
  return EUROPE.includes(country) ? "europe" : "asia_other";
}

export const initials = (name: string): string =>
  name.replace(/-/g, " ").split(/\s+/).filter(Boolean).slice(0, 2).map((word) => [...word][0] ?? "").join("").toLocaleUpperCase();

/** Refuse data that could break a screen later. */
export function checkSnapshot(value: unknown): Snapshot {
  const data = value as Snapshot;
  if (!data || data.schema !== SCHEMA || ![data.awards, data.categories, data.records].every(Array.isArray)) {
    throw new AwardsDataError("schema");
  }
  const awards = new Set(data.awards.map((award) => award.id));
  const kinds = ["movie", "tv"];
  if (!data.awards.every((award) => typeof award.id === "string" && (AWARD_KINDS as readonly string[]).includes(award.kind))) {
    throw new AwardsDataError("awards");
  }
  if (!data.categories.every((row) => awards.has(row.award) && kinds.includes(row.media) && (GROUPS as readonly string[]).includes(row.group))) {
    throw new AwardsDataError("categories");
  }
  const categories = new Set(data.categories.map((row) => row.id));
  if (!data.records.every((row) =>
    categories.has(row.category) && awards.has(row.award) && kinds.includes(row.media) && ["winner", "nominee"].includes(row.result) &&
    Number.isInteger(row.year) && typeof row.title === "object" && row.title !== null &&
    (row.tmdb_id == null || (Number.isInteger(row.tmdb_id) && row.tmdb_id > 0)))) {
    throw new AwardsDataError("records");
  }
  return data;
}

export type AwardsQuery = {
  media: MediaKind; award: string; category: string; kind: string; nominees: boolean; text: string; hideWatched: boolean;
};
export const EVERYTHING: AwardsQuery = { media: "movie", award: "", category: "", kind: "", nominees: false, text: "", hideWatched: false };

/** Watched titles by TMDb id or by name, because many records have no id. */
export class Watched {
  private readonly keys = new Set<string>();

  add(media: MediaKind, id: number, ...names: string[]): void {
    this.keys.add(`${media}#${id}`);
    for (const name of names) {
      const key = normalizeTitle(name);
      if (key) this.keys.add(`${media}=${key}`);
    }
  }

  has(record: RawRecord): boolean {
    if (record.tmdb_id && this.keys.has(`${record.media}#${record.tmdb_id}`)) return true;
    return Object.values(record.title).some((name) => name && this.keys.has(`${record.media}=${normalizeTitle(name)}`));
  }
}

const compare = <T extends string | number>(a: T, b: T): number => (a < b ? -1 : a > b ? 1 : 0);

export class AwardsCatalog {
  readonly sample: boolean;
  readonly generated: string;
  readonly awards: Award[];
  readonly records: AwardRecord[];
  private readonly byAward = new Map<string, { award: Award; rank: number }>();
  private readonly byCategory = new Map<string, Category>();
  private readonly byId = new Map<string, AwardRecord>();
  private readonly searched = new Map<string, string[]>();

  constructor(data: Snapshot) {
    checkSnapshot(data);
    this.sample = data.sample === true;
    this.generated = data.generated ?? "";
    this.awards = data.awards;
    data.awards.forEach((award, rank) => this.byAward.set(award.id, { award, rank }));
    for (const category of data.categories) this.byCategory.set(category.id, category);
    const seen = new Map<string, number>();
    const rows = data.records.map((raw): AwardRecord => {
      const base = [raw.category, raw.year, raw.title.original ?? "", raw.person ?? ""].join("|");
      const count = seen.get(base) ?? 0;
      seen.set(base, count + 1);
      return { ...raw, id: count ? `${base}|${count}` : base };
    });
    // Sorted once; every list below keeps this order.
    this.records = this.sorted(rows);
    for (const record of this.records) this.byId.set(record.id, record);
  }

  award(id: string): Award | undefined {
    return this.byAward.get(id)?.award;
  }

  category(id: string): Category | undefined {
    return this.byCategory.get(id);
  }

  record(id: string): AwardRecord | undefined {
    return this.byId.get(id);
  }

  mediaOf(award: string): MediaKind[] {
    const media = this.award(award)?.media;
    return media?.length ? media : ["movie", "tv"];
  }

  /** Featured ones first, then by region. */
  groups(): [key: string, awards: Award[]][] {
    const groups = new Map<string, Award[]>(["featured", "international", "north_america", "turkey", "europe", "asia_other"].map((key) => [key, []]));
    for (const award of this.awards) groups.get(award.featured ? "featured" : regionOf(award.country))?.push(award);
    return [...groups].filter(([, awards]) => awards.length > 0);
  }

  /** Category ids of one award, or `group:<name>` for all awards. */
  categoriesFor(award: string, media: MediaKind): string[] {
    if (!award) return GENERIC[media].map((group) => GROUP_PREFIX + group);
    return [...this.byCategory.values()]
      .filter((row) => row.award === award && row.media === media)
      .sort((a, b) => (a.order ?? 0) - (b.order ?? 0) || compare(a.id, b.id))
      .map((row) => row.id);
  }

  private matches(record: AwardRecord, needle: string): boolean {
    let words = this.searched.get(record.id);
    if (!words) {
      const labels = [record.title, record.ceremony, this.category(record.category)?.name, this.award(record.award)?.name];
      words = [record.person ?? "", ...labels.flatMap((label) => Object.values(label ?? {}) as string[])].map(normalizeTitle);
      this.searched.set(record.id, words);
    }
    return words.some((word) => word.includes(needle));
  }

  query(query: AwardsQuery, watched?: Watched): AwardRecord[] {
    const needle = normalizeTitle(query.text.trim());
    const group = query.category.startsWith(GROUP_PREFIX) ? query.category.slice(GROUP_PREFIX.length) : "";
    return this.records.filter((record) =>
      record.media === query.media &&
      (!query.award || record.award === query.award) &&
      (!query.kind || this.award(record.award)?.kind === query.kind) &&
      (group ? this.category(record.category)?.group === group : !query.category || record.category === query.category) &&
      (query.nominees || record.result === "winner") &&
      !(query.hideWatched && watched?.has(record)) &&
      (!needle || this.matches(record, needle)));
  }

  /** Newest ceremony first; then award, category and winners first. */
  private sorted(rows: AwardRecord[]): AwardRecord[] {
    const keyed = rows.map((row) => ({
      row, name: normalizeTitle(row.title.original ?? ""), rank: this.byAward.get(row.award)?.rank ?? Infinity,
      order: this.byCategory.get(row.category)?.order ?? 0, date: row.date ?? "",
    }));
    keyed.sort((a, b) =>
      b.row.year - a.row.year || compare(b.date, a.date) || compare(a.rank, b.rank) || a.order - b.order ||
      Number(a.row.result !== "winner") - Number(b.row.result !== "winner") || compare(a.name, b.name));
    return keyed.map(({ row }) => row);
  }

  /** Everyone in the same category and year. */
  nominees(record: AwardRecord): AwardRecord[] {
    return this.records.filter((row) => row.category === record.category && row.year === record.year);
  }

  /** Winners of the other categories at the same ceremony. */
  ceremony(record: AwardRecord): AwardRecord[] {
    return this.records.filter((row) =>
      row.award === record.award && row.year === record.year && row.category !== record.category && row.result === "winner");
  }

  /** Other awards of the same person, or of the same title. */
  others(record: AwardRecord): AwardRecord[] {
    const work = normalizeTitle(record.title.original ?? "");
    return this.records.filter((row) => row.id !== record.id && (record.person
      ? row.person === record.person
      : !row.person && row.media === record.media && normalizeTitle(row.title.original ?? "") === work));
  }

  /** Three unwatched winners; another three in the next round. */
  picks(rows: AwardRecord[], watched: Watched, round: number, size = 3): AwardRecord[] {
    const pool = new Map<string, AwardRecord>();
    for (const row of rows) {
      const key = normalizeTitle(row.title.original ?? "");
      if (row.result === "winner" && !pool.has(key) && !watched.has(row)) pool.set(key, row);
    }
    const all = [...pool.values()];
    return Array.from({ length: Math.min(size, all.length) }, (_, at) => all[(round * size + at) % all.length] as AwardRecord);
  }
}

/** Find a record without a TMDb id; only an equal title counts. */
export async function findCard(record: RawRecord, search: (words: string) => Promise<Card[]>): Promise<Card | null> {
  const names = [...new Set([record.title.original, record.title.en, record.title.tr].map((name) => (name ?? "").trim()).filter(Boolean))];
  const wanted = new Set(names.map(normalizeTitle));
  let fallback: Card | null = null;
  for (const name of names) {
    for (const card of await search(name)) {
      if (!wanted.has(normalizeTitle(card.title)) && !wanted.has(normalizeTitle(card.localTitle ?? ""))) continue;
      const year = Number(card.year);
      // Awards follow the release by up to two years.
      if (record.media === "tv" || (record.year - 2 <= year && year <= record.year)) return card;
      fallback ??= card;
    }
  }
  return fallback;
}
