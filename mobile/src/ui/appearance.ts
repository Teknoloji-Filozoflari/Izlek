/**
 * The colours, corners and backgrounds a user can choose.
 *
 * The options are the desktop's own file. The desktop computes the same colours
 * in `ui/appearance.py`; both are checked against `sync-spec/appearance.json`.
 */

import type { Obj } from "../core/json.ts";

export interface Look extends Obj {
  /** One of the named colours, or `#rrggbb`. */
  accent: string;
  tone: string;
  /** A drawing, `none` or `photo`. */
  background: string;
  dim: number;
  blur: number;
  corners: string;
  line: string;
  /** How much of the background shows through the panels, in per cent. */
  clear: number;
}
export type Mode = "dark" | "light";
export type Colors = { [key: string]: string };
type Shade = { id: string; hue?: number; chroma?: number; dark?: number; light?: number };

export interface Options {
  defaults: Look;
  accents: Shade[];
  tones: Shade[];
  corners: { [id: string]: number };
  lines: { [id: string]: number };
  backgrounds: { id: string; inks: string[] }[];
  presets: { id: string; mode?: Mode; look: Partial<Look> }[];
  base: { [app: string]: { [mode in Mode]: Colors } };
}

const TEXTS = ["text", "textSoft", "textMuted"];
const ACCENTS = ["accent", "accentText", "accentSurface"];
const READABLE = 4.5;
export const RANGES = { dim: [0, 90], blur: [0, 30], clear: [0, 50] } as const;

const ids = (items: { id: string }[]): string[] => items.map((item) => item.id);

/** A complete look; whatever is unknown or out of range becomes the default. */
export function cleanLook(options: Options, look: unknown): Look {
  const known: { [key: string]: string[] } = {
    accent: ids(options.accents), tone: ids(options.tones), background: ["none", "photo", ...ids(options.backgrounds)],
    corners: Object.keys(options.corners), line: Object.keys(options.lines),
  };
  const result: Obj = { ...options.defaults };
  for (const [key, value] of Object.entries(typeof look === "object" && look !== null ? look : {})) {
    const range = Object.hasOwn(RANGES, key) ? RANGES[key as keyof typeof RANGES] : null;
    if (range) {
      if (Number.isFinite(value)) result[key] = Math.min(range[1], Math.max(range[0], Math.round(value as number)));
    } else if (Object.hasOwn(known, key) && typeof value === "string") {
      if (known[key]?.includes(value)) result[key] = value;
      else if (key === "accent" && /^#[0-9a-f]{6}$/i.test(value)) result[key] = value.toLowerCase();
    }
  }
  return result as Look;
}

type Three = [number, number, number];
const clip = (value: number): number => Math.min(1, Math.max(0, value));
const rgb = (color: string): Three => [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16) / 255) as Three;
const hex = (parts: number[]): string => `#${parts.map((part) => Math.round(255 * clip(part)).toString(16).padStart(2, "0")).join("")}`;
const linear = (part: number): number => (part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4);
const gamma = (part: number): number => (part <= 0.0031308 ? 12.92 * part : 1.055 * part ** (1 / 2.4) - 0.055);

export function oklch(color: string): Three {
  const [r, g, b] = rgb(color).map(linear) as Three;
  const long = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const middle = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const short = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const light = 0.2104542553 * long + 0.793617785 * middle - 0.0040720468 * short;
  const x = 1.9779984951 * long - 2.428592205 * middle + 0.4505937099 * short;
  const y = 0.0259040371 * long + 0.7827717662 * middle - 0.808675766 * short;
  return [light, Math.hypot(x, y), ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360];
}

function unclipped(light: number, chroma: number, hue: number): Three {
  const x = chroma * Math.cos((hue * Math.PI) / 180);
  const y = chroma * Math.sin((hue * Math.PI) / 180);
  const long = (light + 0.3963377774 * x + 0.2158037573 * y) ** 3;
  const middle = (light - 0.1055613458 * x - 0.0638541728 * y) ** 3;
  const short = (light - 0.0894841775 * x - 1.291485548 * y) ** 3;
  return [
    4.0767416621 * long - 3.3077115913 * middle + 0.2309699292 * short,
    -1.2684380046 * long + 2.6097574011 * middle - 0.3413193965 * short,
    -0.0041960863 * long - 0.7034186147 * middle + 1.707614701 * short,
  ];
}

/** The nearest colour a screen can show, by giving up chroma only. */
export function colorOf(light: number, chroma: number, hue: number): string {
  const bright = clip(light);
  let left = chroma;
  let parts = unclipped(bright, left, hue);
  while (left > 0.002 && parts.some((part) => part < -0.001 || part > 1.001)) {
    left -= 0.004;
    parts = unclipped(bright, left, hue);
  }
  return hex(parts.map((part) => gamma(clip(part))));
}

function mix(first: string, second: string, share: number): string {
  const other = rgb(second);
  return hex(rgb(first).map((part, index) => part + ((other[index] ?? 0) - part) * share));
}

function shift(color: string, degrees: number): string {
  const [light, chroma, hue] = oklch(color);
  return colorOf(light, chroma, hue + degrees);
}

export function contrast(first: string, second: string): number {
  const luminance = (color: string): number => {
    const [r, g, b] = rgb(color).map(linear) as Three;
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const [a, b] = [luminance(first), luminance(second)];
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

const accentSurface = (accent: string, colors: Colors, dark: boolean): string => mix(colors["surface"] ?? "", accent, dark ? 0.17 : 0.14);

/** Accent coloured text has to be read on panels and on its own soft surface. */
function readable(start: string, colors: Colors, dark: boolean): string {
  let accent = start;
  let [light, chroma, hue] = oklch(accent);
  while ((dark ? light < 0.98 : light > 0.05) &&
    (contrast(accent, colors["elevated"] ?? "") < READABLE || contrast(accent, accentSurface(accent, colors, dark)) < READABLE)) {
    light += dark ? 0.01 : -0.01;
    accent = colorOf(light, chroma, hue);
  }
  return accent;
}

/** Every colour a look changes. The default look returns the app's own colours. */
export function paletteOf(options: Options, look: Look, mode: Mode, app = "phone"): Colors {
  const base = options.base[app]?.[mode] ?? {};
  const dark = mode === "dark";
  const colors = { ...base };
  const tone = options.tones.find((item) => item.id === look.tone);
  if (tone?.hue !== undefined) {
    for (const [key, value] of Object.entries(base)) {
      if (ACCENTS.includes(key)) continue;
      let [light, chroma] = oklch(value);
      if (!TEXTS.includes(key)) {
        light += dark ? tone.light ?? 0 : 0;
        chroma = dark ? chroma : Math.max(chroma, 0.012);
      }
      colors[key] = colorOf(light, chroma * (tone.chroma ?? 1), tone.hue);
    }
  }
  const named = options.accents.find((item) => item.id === look.accent);
  if (named?.hue !== undefined || !named) {
    const wanted = named ? colorOf(named[mode] ?? 0.7, named.chroma ?? 0, named.hue ?? 0) : look.accent;
    const accent = readable(wanted, colors, dark);
    colors["accent"] = accent;
    colors["accentText"] = contrast(accent, "#ffffff") > contrast(accent, "#0c1018") ? "#ffffff" : "#0c1018";
  }
  if (tone?.hue !== undefined || named?.hue !== undefined || !named) colors["accentSurface"] = accentSurface(colors["accent"] ?? "", colors, dark);
  if (look.background !== "none") {
    // Quiet text also stands on the picture itself.
    const { text = "", textSoft = "" } = colors;
    colors["textMuted"] = textSoft;
    colors["textSoft"] = mix(textSoft, text, 0.4);
  }
  return colors;
}

/** How much of the background colour lies over the picture. Dark text needs more of it than light text does. */
export const veilOf = (look: Look, mode: Mode): number => (mode === "dark" ? look.dim / 100 : 0.35 + (0.65 * look.dim) / 100);

/** The look after one choice, adjusted so that the choice can be seen. */
export function changedLook(options: Options, look: Look, part: Partial<Look>): Look {
  const result = cleanLook(options, { ...look, ...part });
  if (result.background !== look.background) {
    if (look.background === "none" && result.clear === 0) result.clear = 20;
    if (result.background === "photo") result.dim = Math.max(result.dim, 45);
  }
  return result;
}

/** The colours of a drawn background; see `scripts/make_backgrounds.py`. */
export function inksOf(colors: Colors, mode: Mode): Colors {
  const { accent = "", text = "" } = colors;
  const dark = mode === "dark";
  return {
    accent, text, warm: shift(accent, 50), cool: shift(accent, -45),
    deep: dark ? "#000000" : mix(accent, "#000000", 0.25), glow: dark ? "#ffffff" : accent,
  };
}

/** The boldest frame also takes some of the accent. */
export const lineColor = (colors: Colors, line: string): string =>
  line === "bold" ? mix(colors["border"] ?? "", colors["accent"] ?? "", 0.45) : colors["border"] ?? "";

/** `#rrggbb` with an opacity between 0 and 1. */
export const faded = (color: string, opacity: number): string => `${color}${Math.round(255 * clip(opacity)).toString(16).padStart(2, "0")}`;
