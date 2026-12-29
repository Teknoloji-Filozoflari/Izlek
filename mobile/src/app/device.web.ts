/** Browser stand-in, only for trying the screens without a phone. */

import { MemoryDisk, type Change, type Disk } from "../core/store.ts";
import type { Copies, Secrets } from "./session.ts";

class BrowserDisk extends MemoryDisk {
  constructor() {
    super();
    const saved = JSON.parse(localStorage.getItem("izlek") ?? "[]") as [string, [string, string][]][];
    for (const [space, rows] of saved) this.rows.set(space, new Map(rows));
  }

  override commit(changes: readonly Change[]): void {
    super.commit(changes);
    localStorage.setItem("izlek", JSON.stringify([...this.rows].map(([space, rows]) => [space, [...rows]])));
  }
}

export const openDisk = (): Disk => new BrowserDisk();

export const secrets: Secrets = {
  get: async (name) => sessionStorage.getItem(name),
  set: async (name, value) => (value === null ? sessionStorage.removeItem(name) : sessionStorage.setItem(name, value)),
};

const files = new Map<string, string>();
export const copies: Copies = {
  list: () => [...files.keys()].map((name) => ({ name, made: name.slice("izlek-yedek-".length, -".json".length) })),
  read: async (name) => files.get(name) ?? "",
  write: (name, text) => void files.set(name, text),
  remove: (name) => void files.delete(name),
};

export async function shareText(name: string, text: string): Promise<void> {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  link.download = name;
  link.click();
}

export function pickText(): Promise<string | null> {
  return new Promise((done) => {
    const input = document.createElement("input");
    input.type = "file";
    input.onchange = () => void (input.files?.[0]?.text() ?? Promise.resolve(null)).then(done);
    input.click();
  });
}

const photos = new Map<string, string>();
export const photoUri = (name: string): string => photos.get(name) ?? "";
export const clearPhotos = (keep: string | null): void => {
  for (const name of [...photos.keys()]) if (name !== keep) photos.delete(name);
};

export function pickPhoto(): Promise<string | null> {
  return new Promise((done, fail) => {
    const input = document.createElement("input");
    input.type = "file";
    input.onchange = () => {
      const file = input.files?.[0];
      if (!file) return done(null);
      if (!file.type.startsWith("image/")) return fail(new Error("no picture"));
      const name = `foto-${Date.now()}`;
      photos.set(name, URL.createObjectURL(file));
      done(name);
    };
    input.click();
  });
}

export const clipboardText = (): Promise<string> => navigator.clipboard.readText();
export const deviceName = (): string => "Tarayıcı";
