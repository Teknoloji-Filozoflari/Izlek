/** The masks of the drawn backgrounds, tall and small; see `scripts/make_backgrounds.py`. The bundler needs every name. */

export type Masks = { [ink: string]: [tall: number, small: number] };

export const DRAWINGS: { [id: string]: () => Masks } = {
  galaxy: () => ({
    accent: [require("../../../src/izlek/resources/appearance/galaxy-accent-tall.png") as number, require("../../../src/izlek/resources/appearance/galaxy-accent-small.png") as number],
    warm: [require("../../../src/izlek/resources/appearance/galaxy-warm-tall.png") as number, require("../../../src/izlek/resources/appearance/galaxy-warm-small.png") as number],
    cool: [require("../../../src/izlek/resources/appearance/galaxy-cool-tall.png") as number, require("../../../src/izlek/resources/appearance/galaxy-cool-small.png") as number],
    text: [require("../../../src/izlek/resources/appearance/galaxy-text-tall.png") as number, require("../../../src/izlek/resources/appearance/galaxy-text-small.png") as number],
    glow: [require("../../../src/izlek/resources/appearance/galaxy-glow-tall.png") as number, require("../../../src/izlek/resources/appearance/galaxy-glow-small.png") as number],
  }),
  stars: () => ({
    accent: [require("../../../src/izlek/resources/appearance/stars-accent-tall.png") as number, require("../../../src/izlek/resources/appearance/stars-accent-small.png") as number],
    text: [require("../../../src/izlek/resources/appearance/stars-text-tall.png") as number, require("../../../src/izlek/resources/appearance/stars-text-small.png") as number],
  }),
  aurora: () => ({
    accent: [require("../../../src/izlek/resources/appearance/aurora-accent-tall.png") as number, require("../../../src/izlek/resources/appearance/aurora-accent-small.png") as number],
    warm: [require("../../../src/izlek/resources/appearance/aurora-warm-tall.png") as number, require("../../../src/izlek/resources/appearance/aurora-warm-small.png") as number],
    cool: [require("../../../src/izlek/resources/appearance/aurora-cool-tall.png") as number, require("../../../src/izlek/resources/appearance/aurora-cool-small.png") as number],
    deep: [require("../../../src/izlek/resources/appearance/aurora-deep-tall.png") as number, require("../../../src/izlek/resources/appearance/aurora-deep-small.png") as number],
    text: [require("../../../src/izlek/resources/appearance/aurora-text-tall.png") as number, require("../../../src/izlek/resources/appearance/aurora-text-small.png") as number],
  }),
  mountains: () => ({
    accent: [require("../../../src/izlek/resources/appearance/mountains-accent-tall.png") as number, require("../../../src/izlek/resources/appearance/mountains-accent-small.png") as number],
    deep: [require("../../../src/izlek/resources/appearance/mountains-deep-tall.png") as number, require("../../../src/izlek/resources/appearance/mountains-deep-small.png") as number],
    glow: [require("../../../src/izlek/resources/appearance/mountains-glow-tall.png") as number, require("../../../src/izlek/resources/appearance/mountains-glow-small.png") as number],
  }),
  waves: () => ({
    accent: [require("../../../src/izlek/resources/appearance/waves-accent-tall.png") as number, require("../../../src/izlek/resources/appearance/waves-accent-small.png") as number],
    warm: [require("../../../src/izlek/resources/appearance/waves-warm-tall.png") as number, require("../../../src/izlek/resources/appearance/waves-warm-small.png") as number],
    cool: [require("../../../src/izlek/resources/appearance/waves-cool-tall.png") as number, require("../../../src/izlek/resources/appearance/waves-cool-small.png") as number],
  }),
  curtain: () => ({
    accent: [require("../../../src/izlek/resources/appearance/curtain-accent-tall.png") as number, require("../../../src/izlek/resources/appearance/curtain-accent-small.png") as number],
    glow: [require("../../../src/izlek/resources/appearance/curtain-glow-tall.png") as number, require("../../../src/izlek/resources/appearance/curtain-glow-small.png") as number],
  }),
  film: () => ({
    accent: [require("../../../src/izlek/resources/appearance/film-accent-tall.png") as number, require("../../../src/izlek/resources/appearance/film-accent-small.png") as number],
    warm: [require("../../../src/izlek/resources/appearance/film-warm-tall.png") as number, require("../../../src/izlek/resources/appearance/film-warm-small.png") as number],
    deep: [require("../../../src/izlek/resources/appearance/film-deep-tall.png") as number, require("../../../src/izlek/resources/appearance/film-deep-small.png") as number],
  }),
  dots: () => ({
    accent: [require("../../../src/izlek/resources/appearance/dots-accent-tall.png") as number, require("../../../src/izlek/resources/appearance/dots-accent-small.png") as number],
  }),
};
