/** Ask TMDb and keep only what this app shows. */

import { isObj, timestamp, type Json, type Obj } from "./json.ts";
import type { Card, Detail, EpisodeMeta, Meta, Person, SeasonMeta } from "./meta.ts";
import type { MediaKind } from "./records.ts";

const API = "https://api.themoviedb.org/3";
const IMAGES = "https://image.tmdb.org/t/p";
const TIMEOUT_MS = 12_000;
/** TMDb adds at most twenty parts to one answer. */
const PARTS = 20;

/** The desktop hides titles that only a few people have rated. */
const MIN_VOTES = 100;
const LAST_PAGE = 500;

/** Scores are tenths, so 65 is 6.5; `0` and `""` mean all. */
export type Filters = { year: number; genre: number; country: string; min: number; max: number };
export const NO_FILTERS: Filters = { year: 0, genre: 0, country: "", min: 0, max: 100 };
export type Role = "actor" | "director";
export type Found = { cards: Card[]; more: boolean };

export type TmdbCode = "token" | "network" | "busy" | "missing" | "failed";

export class TmdbError extends Error {
  readonly code: TmdbCode;

  constructor(code: TmdbCode) {
    super(code);
    this.code = code;
  }
}

export function imageUrl(path: string | null | undefined, size: "w185" | "w342" | "w780"): string | null {
  return path ? `${IMAGES}/${size}${path}` : null;
}

const obj = (value: Json | undefined): Obj => (isObj(value) ? value : {});
const list = (value: Json | undefined): Obj[] => (Array.isArray(value) ? value.filter(isObj) : []);
const text = (value: Json | undefined): string => (typeof value === "string" ? value : "");
const number = (value: Json | undefined): number => (typeof value === "number" && Number.isFinite(value) ? value : 0);
const day = (value: Json | undefined): string | null =>
  typeof value === "string" && /^\d{4}-\d\d-\d\d/.test(value) ? value.slice(0, 10) : null;

export function cardOf(kind: MediaKind, item: Obj): Card {
  const local = text(item["title"]) || text(item["name"]);
  const title = text(item["original_title"]) || text(item["original_name"]) || local;
  return {
    id: number(item["id"]),
    kind,
    title,
    ...(local && local !== title ? { localTitle: local } : {}),
    poster: text(item["poster_path"]) || null,
    year: (day(item["release_date"]) ?? day(item["first_air_date"]) ?? "").slice(0, 4),
    vote: number(item["vote_average"]),
  };
}

function episodesOf(season: Obj): EpisodeMeta[] {
  return list(season["episodes"]).map((item) => [
    number(item["episode_number"]), text(item["name"]), day(item["air_date"]), number(item["runtime"]) || null,
  ]);
}

/** Meta from a saved `detail` answer; also used for backups of the desktop. */
export function metaFrom(kind: MediaKind, detail: Obj, seasons: Map<number, Obj>, region: string): Meta {
  const card = cardOf(kind, detail);
  const next = obj(detail["next_episode_to_air"]);
  const finales: [number, number][] = [];
  for (const [season, value] of seasons) {
    for (const item of list(value["episodes"])) {
      if (item["episode_type"] === "finale") finales.push([season, number(item["episode_number"])]);
    }
  }
  return {
    title: card.title,
    localTitle: text(detail["title"]) || text(detail["name"]) || card.title,
    poster: card.poster,
    backdrop: text(detail["backdrop_path"]) || null,
    date: day(detail["release_date"]) ?? day(detail["first_air_date"]),
    vote: card.vote,
    runtime: number(detail["runtime"]) || null,
    genres: list(detail["genres"]).map((item) => [number(item["id"]), text(item["name"])]),
    state: text(detail["status"]),
    seasons: list(detail["seasons"]).map((item): SeasonMeta => ({
      number: number(item["season_number"]),
      count: number(item["episode_count"]),
      name: text(item["name"]),
      episodes: episodesOf(seasons.get(number(item["season_number"])) ?? {}),
    })),
    next: next["id"] === undefined ? null : {
      season: number(next["season_number"]), episode: number(next["episode_number"]),
      air: day(next["air_date"]), name: text(next["name"]),
    },
    finales,
    provider: providersOf(detail, region).names[0] ?? "",
    full: true,
    fetchedAt: timestamp(),
  };
}

function providersOf(detail: Obj, region: string): Detail["providers"] {
  const here = obj(obj(obj(detail["watch/providers"])["results"])[region]);
  const names = ["flatrate", "free", "ads"].flatMap((group) =>
    list(here[group]).map((item) => text(item["provider_name"])),
  );
  return { link: text(here["link"]) || null, names: [...new Set(names.filter(Boolean))] };
}

function trailerOf(detail: Obj, language: string): string | null {
  const wanted = language.split("-")[0];
  const videos = list(obj(detail["videos"])["results"]).filter(
    (item) => item["site"] === "YouTube" && item["type"] === "Trailer" && /^[\w-]+$/.test(text(item["key"])),
  );
  const score = (item: Obj) =>
    (item["iso_639_1"] === wanted ? 4 : item["iso_639_1"] === "en" ? 2 : 0) + (item["official"] === true ? 1 : 0);
  const best = videos.sort((a, b) => score(b) - score(a))[0];
  return best ? `https://www.youtube.com/watch?v=${text(best["key"])}` : null;
}

function detailFrom(kind: MediaKind, detail: Obj, language: string, region: string): Detail {
  const person = (item: Obj, role: string): Person => ({
    id: number(item["id"]), name: text(item["name"]), role, photo: text(item["profile_path"]) || null,
  });
  const credits = obj(detail["credits"]);
  const makers = kind === "tv"
    ? list(detail["created_by"])
    : list(credits["crew"]).filter((item) => item["job"] === "Director");
  return {
    overview: text(detail["overview"]),
    cast: list(credits["cast"]).slice(0, 15).map((item) => person(item, text(item["character"]))),
    makers: [...new Set(makers.map((item) => text(item["name"])))],
    trailer: trailerOf(detail, language),
    providers: providersOf(detail, region),
    similar: list(obj(detail["recommendations"])["results"]).slice(0, 15).map((item) => cardOf(kind, item)),
    language,
  };
}

const found = (kind: MediaKind, page: number, answer: Obj): Found => ({
  cards: list(answer["results"]).map((item) => cardOf(kind, item)).filter((card) => card.id > 0 && card.title),
  more: page < Math.min(number(answer["total_pages"]), LAST_PAGE),
});

export class Tmdb {
  private readonly token: string;
  private readonly language: string;
  private readonly region: string;

  constructor(token: string, language: string, region: string) {
    this.token = token;
    this.language = language;
    this.region = region;
  }

  private async get(path: string, params: { [name: string]: string } = {}): Promise<Obj> {
    const query = Object.entries(params).map(([name, value]) => `${name}=${encodeURIComponent(value)}`).join("&");
    for (let attempt = 0; ; attempt += 1) {
      const stop = new AbortController();
      const timer = setTimeout(() => stop.abort(), TIMEOUT_MS);
      let answer: Response;
      let body: string;
      try {
        answer = await fetch(`${API}${path}${query ? `?${query}` : ""}`, {
          signal: stop.signal, headers: { Accept: "application/json", Authorization: `Bearer ${this.token}` },
        });
        body = await answer.text();
      } catch {
        throw new TmdbError("network");
      } finally {
        clearTimeout(timer);
      }
      if (answer.status === 429 && attempt === 0) {
        const wait = Number(answer.headers.get("retry-after"));
        await new Promise((done) => setTimeout(done, Math.min(Number.isFinite(wait) && wait > 0 ? wait : 1, 3) * 1000));
        continue;
      }
      if (answer.status === 401 || answer.status === 403) throw new TmdbError("token");
      if (answer.status === 404) throw new TmdbError("missing");
      if (answer.status === 429 || answer.status >= 500) throw new TmdbError("busy");
      if (!answer.ok) throw new TmdbError("failed");
      try {
        const value = JSON.parse(body) as Json;
        if (isObj(value)) return value;
      } catch {
        // Falls through to the same readable problem.
      }
      throw new TmdbError("failed");
    }
  }

  /** Fails with the code `token` when TMDb does not accept it. */
  async check(): Promise<void> {
    const answer = await this.get("/authentication");
    if (answer["success"] !== true) throw new TmdbError("token");
  }

  async search(kind: MediaKind, words: string, page = 1): Promise<Found> {
    return found(kind, page, await this.get(`/search/${kind}`, {
      query: words, page: String(page), language: this.language, include_adult: "false",
    }));
  }

  /** Popular titles that match the filters. */
  async discover(kind: MediaKind, filters: Filters, page = 1): Promise<Found> {
    return found(kind, page, await this.get(`/discover/${kind}`, {
      page: String(page), language: this.language, sort_by: "popularity.desc", "vote_count.gte": String(MIN_VOTES),
      "vote_average.gte": (filters.min / 10).toFixed(1), "vote_average.lte": (filters.max / 10).toFixed(1),
      ...(filters.year ? { [kind === "movie" ? "primary_release_year" : "first_air_date_year"]: String(filters.year) } : {}),
      ...(filters.genre ? { with_genres: String(filters.genre) } : {}),
      ...(filters.country ? { with_origin_country: filters.country } : {}),
    }));
  }

  /** Those known for the asked role come first; nobody is left out. */
  async people(words: string, role: Role): Promise<Person[]> {
    const answer = await this.get("/search/person", { query: words, page: "1", language: this.language, include_adult: "false" });
    const known = role === "actor" ? "Acting" : "Directing";
    return list(answer["results"])
      .sort((a, b) => Number(a["known_for_department"] !== known) - Number(b["known_for_department"] !== known))
      .map((item) => ({
        id: number(item["id"]), name: text(item["name"]), photo: text(item["profile_path"]) || null,
        role: list(item["known_for"]).map((work) => text(work["title"]) || text(work["name"])).filter(Boolean).join(", "),
      }))
      .filter((person) => person.id > 0 && person.name);
  }

  /** What someone acted in or directed, newest first. */
  async works(person: number, kind: MediaKind, role: Role): Promise<Card[]> {
    const answer = await this.get(`/person/${person}/${kind}_credits`, { language: this.language });
    const items = role === "actor" ? list(answer["cast"]) : list(answer["crew"]).filter((item) => item["job"] === "Director");
    const dated = new Map(items.map((item) => [number(item["id"]), { card: cardOf(kind, item), date: day(item["release_date"]) ?? day(item["first_air_date"]) ?? "" }]));
    return [...dated.values()]
      .sort((a, b) => (a.date === b.date ? b.card.id - a.card.id : a.date < b.date ? 1 : -1))
      .map(({ card }) => card).filter((card) => card.id > 0 && card.title);
  }

  /** A title with everything its page shows, and all episodes of a show. */
  async title(kind: MediaKind, id: number): Promise<{ meta: Meta; detail: Detail }> {
    const parts = ["credits", "videos", "recommendations", "watch/providers"];
    const seasonParts = (from: number, count: number) =>
      Array.from({ length: count }, (_, at) => `season/${from + at}`);
    const first = kind === "tv" ? PARTS - parts.length : 0;
    const spoken = this.language.split("-")[0] ?? "en";
    const answer = await this.get(`/${kind}/${id}`, {
      language: this.language,
      append_to_response: [...parts, ...seasonParts(0, first)].join(","),
      include_video_language: [...new Set([spoken, "en"]), "null"].join(","),
    });
    if (number(answer["id"]) !== id) throw new TmdbError("failed");
    const seasons = new Map<number, Obj>();
    const collect = (from: Obj) => {
      for (const [name, value] of Object.entries(from)) {
        if (name.startsWith("season/") && isObj(value)) seasons.set(Number(name.slice("season/".length)), value);
      }
    };
    collect(answer);
    const later = list(answer["seasons"]).map((item) => number(item["season_number"])).filter((n) => !seasons.has(n));
    for (let at = 0; at < later.length; at += PARTS) {
      collect(await this.get(`/tv/${id}`, {
        language: this.language,
        append_to_response: later.slice(at, at + PARTS).map((season) => `season/${season}`).join(","),
      }));
    }
    return {
      meta: metaFrom(kind, answer, seasons, this.region),
      detail: detailFrom(kind, answer, this.language, this.region),
    };
  }
}
