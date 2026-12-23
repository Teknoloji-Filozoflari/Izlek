/**
 * Everything the app keeps, as JSON values in named spaces.
 *
 * Personal data is stored as the synchronisation records themselves, so tags,
 * people and fields of a newer İzlek survive although this app never shows them.
 * A write either happens completely or not at all.
 */

import type { Json } from "./json.ts";

export type Change = readonly [space: string, key: string, value: string | null];

/** Durable storage behind the store; `commit` must be atomic. */
export interface Disk {
  load(except: readonly string[]): Iterable<readonly [space: string, key: string, value: string]>;
  read(space: string, key: string): string | null;
  commit(changes: readonly Change[]): void;
}

/** Large values that are read when needed instead of being kept in memory. */
const ON_DEMAND = ["detail", "awards"];

export interface Reader {
  get<T extends Json>(space: string, key: string): T | undefined;
  entries<T extends Json>(space: string): [string, T][];
}

export class Tx implements Reader {
  readonly changes = new Map<string, Map<string, Json | undefined>>();
  readonly store: Store;

  constructor(store: Store) {
    this.store = store;
  }

  get<T extends Json>(space: string, key: string): T | undefined {
    const changed = this.changes.get(space);
    if (changed?.has(key)) return changed.get(key) as T | undefined;
    return this.store.get<T>(space, key);
  }

  entries<T extends Json>(space: string): [string, T][] {
    const changed = this.changes.get(space);
    const saved = this.store.entries<T>(space);
    if (!changed) return saved;
    const result = saved.filter(([key]) => !changed.has(key));
    for (const [key, value] of changed) {
      if (value !== undefined) result.push([key, value as T]);
    }
    return result;
  }

  set(space: string, key: string, value: Json | undefined): void {
    let changed = this.changes.get(space);
    if (!changed) this.changes.set(space, (changed = new Map()));
    changed.set(key, value);
  }

  delete(space: string, key: string): void {
    this.set(space, key, undefined);
  }

  clear(space: string): void {
    for (const [key] of this.entries(space)) this.delete(space, key);
  }
}

export class Store implements Reader {
  /** Grows with every write; screens compare it to know when to redraw. */
  version = 0;
  private readonly disk: Disk;
  private readonly spaces = new Map<string, Map<string, Json>>();
  private readonly listeners = new Set<(spaces: ReadonlySet<string>) => void>();

  constructor(disk: Disk) {
    this.disk = disk;
    for (const [space, key, value] of disk.load(ON_DEMAND)) {
      this.space(space).set(key, JSON.parse(value) as Json);
    }
  }

  private space(name: string): Map<string, Json> {
    let found = this.spaces.get(name);
    if (!found) this.spaces.set(name, (found = new Map()));
    return found;
  }

  get<T extends Json>(space: string, key: string): T | undefined {
    if (ON_DEMAND.includes(space)) {
      const text = this.disk.read(space, key);
      return text === null ? undefined : (JSON.parse(text) as T);
    }
    return this.spaces.get(space)?.get(key) as T | undefined;
  }

  entries<T extends Json>(space: string): [string, T][] {
    return [...(this.spaces.get(space) ?? [])] as [string, T][];
  }

  /** Run `work` and keep all of its changes, or none when anything fails. */
  write<R>(work: (tx: Tx) => R): R {
    const tx = new Tx(this);
    const result = work(tx);
    const changes: Change[] = [];
    for (const [space, values] of tx.changes) {
      for (const [key, value] of values) {
        changes.push([space, key, value === undefined ? null : JSON.stringify(value)]);
      }
    }
    if (!changes.length) return result;
    this.disk.commit(changes);
    for (const [space, values] of tx.changes) {
      if (ON_DEMAND.includes(space)) continue;
      const saved = this.space(space);
      for (const [key, value] of values) {
        if (value === undefined) saved.delete(key);
        else saved.set(key, value);
      }
    }
    this.version += 1;
    const spaces = new Set(tx.changes.keys());
    for (const listener of [...this.listeners]) listener(spaces);
    return result;
  }

  subscribe(listener: (spaces: ReadonlySet<string>) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }
}

export class MemoryDisk implements Disk {
  readonly rows = new Map<string, Map<string, string>>();

  *load(except: readonly string[]): Iterable<readonly [string, string, string]> {
    for (const [space, values] of this.rows) {
      if (except.includes(space)) continue;
      for (const [key, value] of values) yield [space, key, value];
    }
  }

  read(space: string, key: string): string | null {
    return this.rows.get(space)?.get(key) ?? null;
  }

  commit(changes: readonly Change[]): void {
    for (const [space, key, value] of changes) {
      let values = this.rows.get(space);
      if (!values) this.rows.set(space, (values = new Map()));
      if (value === null) values.delete(key);
      else values.set(key, value);
    }
  }
}
