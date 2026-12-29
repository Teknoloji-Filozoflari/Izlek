/** The colours and frames of the chosen look, and the sizes used on every screen. */

import { createContext, useContext } from "react";

import { cleanLook, faded, inksOf, lineColor, paletteOf, veilOf, type Colors, type Look, type Options } from "./appearance.ts";

export const OPTIONS = require("../../../src/izlek/resources/appearance/appearance.json") as Options;

export interface Palette {
  dark: boolean;
  background: string;
  surface: string;
  /** `surface` for what lies on a page; it lets a chosen background through. */
  panel: string;
  elevated: string;
  border: string;
  text: string;
  textSoft: string;
  textMuted: string;
  accent: string;
  accentText: string;
  accentSurface: string;
  success: string;
  warning: string;
  danger: string;
  /** Width of the lines around fields and choices. */
  line: number;
  /** Width of the line around panels, which have none unless it is asked for. */
  frame: number;
  /** The corner radius that the chosen look makes of `radius`. */
  round: (radius: number) => number;
  look: Look;
  inks: Colors;
  /** How much of `background` lies over the picture. */
  veil: number;
}

const SIGNALS = {
  dark: { success: "#78C59B", warning: "#E5B869", danger: "#FF6B70" },
  light: { success: "#24784E", warning: "#8A5A0C", danger: "#B23A45" },
};
const LARGEST_RADIUS = 36;

export function themeOf(look: Look, dark: boolean): Palette {
  const mode = dark ? "dark" : "light";
  const colors = paletteOf(OPTIONS, look, mode);
  const { background = "", surface = "", elevated = "", text = "", textSoft = "", textMuted = "", accent = "", accentText = "", accentSurface = "" } = colors;
  const line = OPTIONS.lines[look.line] ?? 1;
  const corners = OPTIONS.corners[look.corners] ?? 1;
  return {
    dark, background, surface, elevated, text, textSoft, textMuted, accent, accentText, accentSurface, ...SIGNALS[mode],
    border: lineColor(colors, look.line), line, frame: line > 1 ? line : 0, look, inks: inksOf(colors, mode), veil: veilOf(look, mode),
    panel: look.background === "none" ? surface : faded(surface, 1 - look.clear / 100),
    round: (radius) => (corners === 1 ? radius : Math.min(LARGEST_RADIUS, Math.round(radius * corners))),
  };
}

export const DARK = themeOf(cleanLook(OPTIONS, null), true);

export const ThemeContext = createContext<Palette>(DARK);
export const useTheme = (): Palette => useContext(ThemeContext);

export const SPACE = 16;
export const RADIUS = 14;
/** Smallest comfortable touch size. */
export const TOUCH = 48;
