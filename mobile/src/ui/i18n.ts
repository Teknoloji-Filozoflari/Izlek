/** Texts from the desktop's language files, with its fallback to Turkish. */

import { getLocales } from "expo-localization";

type Pack = { [key: string]: string | Pack };

const PACKS: { [code: string]: () => Pack } = {
  tr: () => require("../../../src/izlek/i18n/locales/tr.json") as Pack,
  en: () => require("../../../src/izlek/i18n/locales/en.json") as Pack,
  az: () => require("../../../src/izlek/i18n/locales/az.json") as Pack,
  es: () => require("../../../src/izlek/i18n/locales/es.json") as Pack,
  ru: () => require("../../../src/izlek/i18n/locales/ru.json") as Pack,
  tk: () => require("../../../src/izlek/i18n/locales/tk.json") as Pack,
  uz: () => require("../../../src/izlek/i18n/locales/uz.json") as Pack,
  kk: () => require("../../../src/izlek/i18n/locales/kk.json") as Pack,
};
export const LANGUAGES = Object.keys(PACKS);

let current = "tr";
export const language = (): string => current;

/** The chosen language, else the phone's, else English. */
export function chooseLanguage(chosen: string): string {
  if (chosen in PACKS) return (current = chosen);
  const found = getLocales().map((locale) => locale.languageCode ?? "").find((code) => code in PACKS);
  return (current = found ?? "en");
}

function find(code: string, key: string): string | null {
  let node: string | Pack | undefined = PACKS[code]?.();
  for (const part of key.split(".")) node = typeof node === "object" ? node[part] : undefined;
  return typeof node === "string" ? node : null;
}

export function t(key: string, values: { [name: string]: string | number } = {}): string {
  const text = find(current, key) ?? find("tr", key) ?? key;
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => (name in values ? String(values[name]) : whole));
}

export const languageName = (code: string): string => find(code, "meta.nativeName") ?? code;
export const tmdbLanguage = (): string => find(current, "meta.tmdb") ?? "en-US";
export const region = (): string => getLocales()[0]?.regionCode ?? "TR";

/** `2026-12-22` as "22 Aralık 2026"; the year is left out for this year. */
export function dayText(day: string | null): string {
  const [year = "", month = "", date = ""] = day?.split("-") ?? [];
  if (!date) return t("episode.no_date");
  const values = { day: Number(date), month: t(`awards.month.${Number(month)}`), year };
  return Number(year) === new Date().getFullYear() ? t("upcoming.date", values) : t("people.date", values);
}

/** `2024-03-10`, `2024-05` or only a year, always with the year. */
export function dateText(value: string): string {
  const [year = "", month = "", day = ""] = value.split("-");
  if (!month) return year;
  const name = t(`awards.month.${Number(month)}`);
  return day ? t("people.date", { day: Number(day), month: name, year }) : `${name} ${year}`;
}

/** A stored UTC moment as "bugün 14:05" or "3 Mart 09:10". */
export function momentText(stamp: string | null): string {
  if (!stamp) return t("server.never");
  const moment = new Date(`${stamp.slice(0, 19)}Z`);
  const two = (value: number) => String(value).padStart(2, "0");
  const time = `${two(moment.getHours())}:${two(moment.getMinutes())}`;
  const day = (date: Date) => `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
  const now = new Date();
  if (day(moment) === day(now)) return t("backup.today_at", { time });
  now.setDate(now.getDate() - 1);
  if (day(moment) === day(now)) return t("backup.yesterday_at", { time });
  return t("backup.date_at", { date: dayText(day(moment)), time });
}
