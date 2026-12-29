/** The colours of a chosen look, on the samples the desktop runs too. */

import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";

import { changedLook, cleanLook, contrast, lineColor, inksOf, paletteOf, veilOf, type Colors, type Look, type Mode, type Options } from "../src/ui/appearance.ts";

const read = <T>(path: string): T => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8")) as T;
const options = read<Options>("../../src/izlek/resources/appearance/appearance.json");
const spec = read<{
  looks: { look: Partial<Look>; mode: Mode; app: string; colors: Colors; inks: Colors; line: string }[];
  clean: { given: unknown; look: Look }[];
}>("../../sync-spec/appearance.json");

test("looks have the desktop's colours", () => {
  for (const { look, mode, app, colors, inks, line } of spec.looks) {
    const full = cleanLook(options, look);
    const found = paletteOf(options, full, mode, app);
    assert.deepEqual(found, colors, JSON.stringify(look));
    assert.deepEqual(inksOf(found, mode), inks);
    assert.equal(lineColor(found, full.line), line);
  }
});

test("a damaged look becomes a usable one", () => {
  for (const { given, look } of spec.clean) assert.deepEqual(cleanLook(options, given), look);
});

test("choosing a background makes it visible", () => {
  const start = cleanLook(options, null);
  const waves = changedLook(options, start, { background: "waves" });
  assert.deepEqual([waves.clear, waves.dim, veilOf(waves, "dark")], [20, 20, 0.2]);
  assert.equal(changedLook(options, waves, { clear: 0 }).clear, 0);
  assert.equal(changedLook(options, waves, { background: "photo" }).dim, 45);
  assert.deepEqual(changedLook(options, start, { accent: "red" }), { ...start, accent: "red" });
  assert.ok(veilOf(waves, "light") > 0.4);
});

test("text stays readable with every accent and tone", () => {
  for (const mode of ["dark", "light"] as const) {
    for (const tone of options.tones) {
      for (const accent of [...options.accents.slice(1).map((item) => item.id), "#000000", "#ffffff", "#7f7f00"]) {
        const colors = paletteOf(options, cleanLook(options, { accent, tone: tone.id }), mode);
        const pairs = [["accent", "elevated"], ["accent", "accentSurface"], ["accentText", "accent"], ["text", "surface"], ["textSoft", "elevated"]] as const;
        for (const [ink, paper] of pairs) assert.ok(contrast(colors[ink] ?? "", colors[paper] ?? "") >= 4.45, `${mode} ${tone.id} ${accent}: ${ink}/${paper}`);
      }
    }
  }
});

test("the bundler is told every mask", () => {
  const source = readFileSync(new URL("../src/ui/drawings.ts", import.meta.url), "utf8");
  const named = [...source.matchAll(/appearance\/([a-z-]+)\.png/g)].map((match) => match[1]);
  assert.deepEqual(named, options.backgrounds.flatMap(({ id, inks }) => inks.flatMap((ink) => [`${id}-${ink}-tall`, `${id}-${ink}-small`])));
});

test("every mask of a drawing is there", () => {
  for (const { id, inks } of options.backgrounds) {
    for (const ink of inks) for (const shape of ["wide", "tall", "small"]) {
      assert.ok(existsSync(new URL(`../../src/izlek/resources/appearance/${id}-${ink}-${shape}.png`, import.meta.url)), `${id} ${ink} ${shape}`);
    }
  }
});
