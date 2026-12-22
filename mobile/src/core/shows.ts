/**
 * Show status, Continue Watching and upcoming episodes.
 *
 * The desktop has the same rules in `services/tv_status.py`, `tv_detail.py`,
 * `continue_watching.py` and `upcoming_episodes.py`; `sync-spec/shows.json` is
 * run by both.
 */

import { daysBetween, localDay, timestamp } from "./json.ts";
import { metaOf, type Meta } from "./meta.ts";
import { patchTitle, titleOf, type Episode, type Status, type Title } from "./records.ts";
import type { Reader, Tx } from "./store.ts";

const CONTINUING = ["Returning Series", "In Production", "Planned"];
export const FINISHED = ["Ended", "Canceled"];

export type Known = { season: number; episode: number; name: string; air: string | null; watched: boolean };

/** Episode records of every show, keyed by show and then `season:episode`. */
export function episodesByShow(reader: Reader): Map<number, Map<string, Episode>> {
  const result = new Map<number, Map<string, Episode>>();
  for (const [key, value] of reader.entries<Episode>("record")) {
    if (!key.startsWith("episode:")) continue;
    const [, show, season, episode] = key.split(":");
    let found = result.get(Number(show));
    if (!found) result.set(Number(show), (found = new Map()));
    found.set(`${Number(season)}:${Number(episode)}`, value);
  }
  return result;
}

function episodesOf(reader: Reader, id: number): Map<string, Episode> {
  return episodesByShow(reader).get(id) ?? new Map();
}

/** TMDb's episodes joined with the ones that only have personal progress. */
export function knownEpisodes(meta: Meta | undefined, own: Map<string, Episode>): Known[] {
  const result = new Map<string, Known>();
  for (const season of meta?.seasons ?? []) {
    for (const [episode, name, air] of season.episodes) {
      const watched = own.get(`${season.number}:${episode}`)?.watched ?? false;
      result.set(`${season.number}:${episode}`, { season: season.number, episode, name, air, watched });
    }
  }
  for (const [key, value] of own) {
    if (result.has(key)) continue;
    const [season = 0, episode = 0] = key.split(":").map(Number);
    result.set(key, { season, episode, name: "", air: null, watched: value.watched });
  }
  return [...result.values()].sort((a, b) => a.season - b.season || a.episode - b.episode);
}

export interface Progress {
  watched: number;
  aired: number;
  unwatchedAired: number;
  /** Episodes TMDb counts but this phone has not read; blocks "watched". */
  missing: number;
  total: number;
}

export function progressOf(meta: Meta | undefined, own: Map<string, Episode>, today = localDay()): Progress {
  // Specials never block or count toward completion.
  const regular = knownEpisodes(meta, own).filter((item) => item.season > 0);
  const seasons = (meta?.full ? meta.seasons : []).filter((season) => season.number > 0);
  const counted = meta?.full ? regular.filter((item) => seasons.some((s) => s.number === item.season)) : regular;
  const aired = counted.filter((item) => item.air !== null && item.air <= today);
  return {
    watched: counted.filter((item) => item.watched).length,
    aired: aired.length,
    unwatchedAired: aired.filter((item) => !item.watched).length,
    missing: meta?.full
      ? seasons.reduce(
          (sum, season) => sum + Math.max(0, season.count - counted.filter((i) => i.season === season.number).length),
          0,
        )
      : 1,
    total: seasons.reduce((sum, season) => sum + season.count, 0),
  };
}

function automaticStatus(current: Status | null, progress: Progress, explicitUnwatch: boolean): Status | null {
  if (progress.watched === 0) return current === null ? null : "WATCHING";
  const allAired = progress.aired > 0 && progress.unwatchedAired === 0;
  const allKnown = progress.total > 0 && progress.watched >= progress.total;
  if (progress.missing === 0 && (allAired || allKnown)) return "WATCHED";
  // A new episode does not demote a finished show; only unwatching does.
  if (current === "WATCHED" && !explicitUnwatch) return current;
  return "WATCHING";
}

/** The fields that change together with a status. */
export function statusChange(before: Title, status: Status | null, manual: boolean, rewatch = false): Partial<Title> {
  const again = status === "WATCHED" && before.status === "WATCHED";
  return {
    status,
    status_is_manual: manual && status !== null,
    watched_at: status !== "WATCHED" ? null : again && !rewatch ? before.watched_at : timestamp(),
    rewatch_count: before.rewatch_count + (again && rewatch ? 1 : 0),
  };
}

/** Apply the automatic status after episodes of a show changed. */
export function refreshStatus(tx: Tx, id: number, explicitUnwatch: boolean): void {
  const media = `tv:${id}`;
  const title = titleOf(tx, media);
  const progress = progressOf(metaOf(tx, media), episodesOf(tx, id));
  const status = automaticStatus(title.status, progress, explicitUnwatch);
  if (status !== title.status || title.status_is_manual) patchTitle(tx, media, statusChange(title, status, false));
}

export interface NextEpisode {
  id: number;
  season: number;
  episode: number;
  name: string;
  watched: number;
  aired: number;
}

/** The first released, unwatched episode of each show that was started. */
export function continueWatching(reader: Reader, today = localDay()): NextEpisode[] {
  const own = episodesByShow(reader);
  const result: (NextEpisode & { at: string })[] = [];
  for (const [key, title] of reader.entries<Title>("record")) {
    if (!key.startsWith("title:tv:") || title.status === null) continue;
    const id = Number(key.slice("title:tv:".length));
    const mine = own.get(id) ?? new Map<string, Episode>();
    const regular = knownEpisodes(metaOf(reader, `tv:${id}`), mine).filter((item) => item.season > 0);
    if (title.status !== "WATCHING" && !regular.some((item) => item.watched)) continue;
    const aired = regular.filter((item) => item.air !== null && item.air <= today);
    const next = aired.find((item) => !item.watched);
    if (!next) continue;
    const at = [...mine.values()].reduce((last, item) => ((item.watched_at ?? "") > last ? item.watched_at ?? "" : last), "");
    result.push({
      id, season: next.season, episode: next.episode, name: next.name,
      watched: aired.filter((item) => item.watched).length, aired: aired.length, at: at || (title.added_at ?? ""),
    });
  }
  result.sort((a, b) => (a.at === b.at ? a.id - b.id : a.at < b.at ? 1 : -1));
  return result.map(({ at: _at, ...item }) => item);
}

export interface UpcomingEpisode {
  id: number;
  season: number;
  episode: number;
  name: string;
  air: string;
  days: number;
  premiere: boolean;
  finale: boolean;
  behind: number;
  started: boolean;
}

export interface Schedule {
  episodes: UpcomingEpisode[];
  /** Continuing shows without a date; `season` is 0 when it is not known. */
  announced: { id: number; season: number }[];
}

export function upcoming(
  reader: Reader, { days = 30, includePlanned = false, today = localDay() } = {},
): Schedule {
  const own = episodesByShow(reader);
  const episodes: UpcomingEpisode[] = [];
  const announced: Schedule["announced"] = [];
  const name = (id: number) => (metaOf(reader, `tv:${id}`)?.title ?? "").toLowerCase();
  for (const [key, title] of reader.entries<Title>("record")) {
    if (!key.startsWith("title:tv:") || title.status === null || title.dismissed) continue;
    if (title.status === "PLANNED" && !includePlanned) continue;
    const id = Number(key.slice("title:tv:".length));
    const meta = metaOf(reader, `tv:${id}`);
    const saved = knownEpisodes(meta, own.get(id) ?? new Map()).filter((item) => item.season > 0);
    const known = [...saved];
    const next = meta?.next;
    if (next && next.season > 0 && !saved.some((i) => i.season === next.season && i.episode === next.episode)) {
      known.push({ season: next.season, episode: next.episode, name: next.name, air: next.air, watched: false });
      known.sort((a, b) => a.season - b.season || a.episode - b.episode);
    }
    const anyWatched = known.some((item) => item.watched);
    const behind = anyWatched ? known.filter((i) => !i.watched && i.air !== null && i.air < today).length : 0;
    const size = (season: number) => meta?.seasons.find((item) => item.number === season)?.count ?? 0;
    const future = known.filter((item) => item.air !== null && item.air >= today);
    for (const item of future) {
      const away = daysBetween(today, item.air as string);
      if (away >= Math.max(1, days) || item.watched) continue;
      const last = size(item.season);
      episodes.push({
        id, season: item.season, episode: item.episode, name: item.name, air: item.air as string, days: away,
        premiere: item.episode === 1,
        finale:
          (meta?.finales ?? []).some(([s, e]) => s === item.season && e === item.episode) ||
          (last > 1 && item.episode === last),
        behind, started: title.status !== "PLANNED" || anyWatched,
      });
    }
    if (!future.length && CONTINUING.includes(meta?.state ?? "")) {
      const newest = Math.max(0, ...saved.filter((i) => i.air !== null && i.air < today).map((i) => i.season));
      const waiting = (meta?.seasons ?? []).map((season) => season.number).filter((number) => number > newest);
      announced.push({ id, season: waiting.length ? Math.min(...waiting) : 0 });
    }
  }
  const order = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);
  episodes.sort(
    (a, b) => order(a.air, b.air) || order(name(a.id), name(b.id)) || a.season - b.season || a.episode - b.episode,
  );
  announced.sort((a, b) => order(name(a.id), name(b.id)));
  return { episodes, announced };
}

/** Episodes marked at once: all of them back, but only released ones forward. */
export function released(items: Known[], today = localDay()): Known[] {
  return items.filter((item, at) =>
    item.air !== null
      ? item.air <= today
      : items.slice(at + 1).some((later) => later.season === item.season && later.air !== null && later.air <= today),
  );
}

