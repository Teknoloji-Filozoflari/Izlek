/** Which titles need TMDb, and storing the answer without touching progress. */

import { emptyMeta, metaOf, type Card, type Detail, type Meta } from "./meta.ts";
import { mentioned } from "./library.ts";
import { titleOf } from "./records.ts";
import { FINISHED } from "./shows.ts";
import type { Store, Tx } from "./store.ts";

const DAY = 86_400_000;
/** TMDb does not allow keeping its data for longer than six months. */
const KEEP_DAYS = 180;
const RENEW_DAYS = 150;

const age = (meta: Meta, now: number): number =>
  meta.fetchedAt ? (now - Date.parse(meta.fetchedAt.slice(0, 23) + "Z")) / DAY : Infinity;

export function isFresh(meta: Meta | undefined, now = Date.now()): boolean {
  return meta !== undefined && meta.full && age(meta, now) < 1;
}

/** Titles without a name first, then running shows once a day, then old ones. */
export function due(store: Store, now = Date.now()): string[] {
  const missing: string[] = [];
  const running: string[] = [];
  const old: string[] = [];
  for (const media of mentioned(store)) {
    const meta = metaOf(store, media);
    if (!meta?.full) missing.push(media);
    else if (age(meta, now) >= RENEW_DAYS) old.push(media);
    else if (
      media.startsWith("tv:") && !FINISHED.includes(meta.state) && age(meta, now) >= 1 &&
      titleOf(store, media).status !== null
    ) running.push(media);
  }
  return [...missing, ...running, ...old];
}

export function putMeta(tx: Tx, media: string, meta: Meta, detail?: Detail): void {
  tx.set("meta", media, meta);
  if (detail) tx.set("detail", media, detail as never);
}

/** Remember a search result so that adding it works at once. */
export function putCard(tx: Tx, card: Card): void {
  const media = `${card.kind}:${card.id}`;
  if (metaOf(tx, media)) return;
  putMeta(tx, media, {
    ...emptyMeta(card.title), localTitle: card.localTitle ?? card.title, poster: card.poster, date: card.year ? `${card.year}-01-01` : null, vote: card.vote,
    fetchedAt: new Date().toISOString(),
  });
}

/** Drop what TMDb no longer lets us keep and titles nobody added. */
export function prune(store: Store, now = Date.now()): void {
  const kept = mentioned(store);
  store.write((tx) => {
    for (const [media, meta] of tx.entries<Meta>("meta")) {
      const days = age(meta, now);
      if (days < (kept.has(media) ? KEEP_DAYS : 7)) continue;
      tx.delete("meta", media);
      tx.delete("detail", media);
    }
  });
}
