/** What this phone keeps of TMDb, separate from personal data. */

import type { Json } from "./json.ts";
import type { MediaKind } from "./records.ts";
import type { Reader } from "./store.ts";

/** Number, name, air date and minutes. */
export type EpisodeMeta = [number: number, name: string, air: string | null, minutes: number | null];
export type SeasonMeta = {
  number: number;
  count: number;
  name: string;
  episodes: EpisodeMeta[];
};
export type NextMeta = { season: number; episode: number; air: string | null; name: string };

/** Small enough to keep in memory for the whole library. */
export type Meta = {
  /** The original title, as on the desktop. */
  title: string;
  localTitle: string;
  poster: string | null;
  backdrop: string | null;
  date: string | null;
  vote: number;
  runtime: number | null;
  genres: [id: number, name: string][];
  /** TMDb's own word, such as `Returning Series`. */
  state: string;
  seasons: SeasonMeta[];
  next: NextMeta | null;
  finales: [season: number, episode: number][];
  provider: string;
  /** False while only a search result is known. */
  full: boolean;
  fetchedAt: string | null;
};

export type Card = { id: number; kind: MediaKind; title: string; localTitle?: string; poster: string | null; year: string; vote: number };
export type Person = { id: number; name: string; role: string; photo: string | null };

/** Read only when a title is opened. */
export type Detail = {
  overview: string;
  cast: Person[];
  makers: string[];
  trailer: string | null;
  providers: { link: string | null; names: string[] };
  similar: Card[];
  language: string;
};

export const metaOf = (reader: Reader, media: string): Meta | undefined => reader.get<Meta & Json>("meta", media);

export const emptyMeta = (title: string): Meta => ({
  title, localTitle: title, poster: null, backdrop: null, date: null, vote: 0, runtime: null, genres: [],
  state: "", seasons: [], next: null, finales: [], provider: "", full: false, fetchedAt: null,
});
