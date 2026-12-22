/** The desktop's colours (`Theme.qml`) and the sizes used on every screen. */

import { createContext, useContext } from "react";

export interface Palette {
  dark: boolean;
  background: string;
  surface: string;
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
}

export const DARK: Palette = {
  dark: true,
  background: "#0C1018",
  surface: "#151B28",
  elevated: "#1C2435",
  border: "#2A3448",
  text: "#F0F3FA",
  textSoft: "#A3B0C4",
  textMuted: "#8A97AC",
  accent: "#62C7B4",
  accentText: "#0C1018",
  accentSurface: "#163330",
  success: "#78C59B",
  warning: "#E5B869",
  danger: "#FF6B70",
};

export const LIGHT: Palette = {
  dark: false,
  background: "#EEF1F5",
  surface: "#FFFFFF",
  elevated: "#F4F7FB",
  border: "#D0D8E2",
  text: "#15202B",
  textSoft: "#4A5A6D",
  textMuted: "#5F6F82",
  accent: "#15755F",
  accentText: "#F4FFFB",
  accentSurface: "#D7F0EA",
  success: "#24784E",
  warning: "#8A5A0C",
  danger: "#B23A45",
};

export const ThemeContext = createContext<Palette>(DARK);
export const useTheme = (): Palette => useContext(ThemeContext);

export const SPACE = 16;
export const RADIUS = 14;
/** Smallest comfortable touch size. */
export const TOUCH = 48;
