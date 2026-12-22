/** Every text the screens ask for is in all of the desktop's language files. */

import assert from "node:assert/strict";
import { globSync, readFileSync } from "node:fs";
import { test } from "node:test";

type Pack = { [key: string]: string | Pack };
const here = new URL("..", import.meta.url).pathname;
const source = globSync("src/{ui,app}/**/*.{ts,tsx}", { cwd: here }).map((name) => readFileSync(here + name, "utf8")).join("\n");
const packs = globSync("../src/izlek/i18n/locales/*.json", { cwd: here }).map((name) => JSON.parse(readFileSync(here + name, "utf8")) as Pack);
const sections = Object.keys(packs[0] ?? {}).join("|");
const find = (pack: Pack, key: string) => key.split(".").reduce<string | Pack | undefined>((node, part) => (typeof node === "object" ? node[part] : undefined), pack);

test("no screen asks for a text that is missing", () => {
  const keys = new Set([...source.matchAll(new RegExp(`"((?:${sections})\\.[a-z_.]+)"`, "g"))].map((match) => match[1] ?? ""));
  assert.ok(keys.size > 100 && packs.length === 8);
  for (const pack of packs) assert.deepEqual([...keys].filter((key) => typeof find(pack, key) !== "string"), []);
});

test("every phone text is used", () => {
  const phone = Object.keys(packs[0]?.["phone"] as Pack);
  assert.deepEqual(phone.filter((key) => !source.includes(`phone.${key}`) && !["theme_dark", "theme_light"].includes(key)), []);
});
