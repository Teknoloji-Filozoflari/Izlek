import { useEffect, useState } from "react";
import { View } from "react-native";

import type { MediaKind } from "../../core/records.ts";
import { NO_FILTERS, type Filters } from "../../core/tmdb.ts";
import { t } from "../i18n.ts";
import { Button, Choices, Field, IconButton, Sheet, Text } from "../parts.tsx";

// The desktop's choices.
const GENRES: { [kind in MediaKind]: [id: number, name: string][] } = {
  movie: [
    [28, "action"], [16, "animation"], [878, "scifi"], [18, "drama"], [53, "thriller"], [35, "comedy"], [80, "crime"], [27, "horror"],
    [12, "adventure"], [10749, "romance"],
  ],
  tv: [
    [10759, "action_adventure"], [10765, "scifi_fantasy"], [18, "drama"], [9648, "mystery"], [35, "comedy"], [80, "crime"],
    [99, "documentary"], [10762, "kids"], [10764, "reality"],
  ],
};
const COUNTRIES = ["TR", "US", "GB", "DE", "FR", "KR", "JP"];
const STEP = 5;

const genreText = (kind: MediaKind, id: number): string => t(`genre.${GENRES[kind].find(([genre]) => genre === id)?.[1] ?? "drama"}`);

/** The active filters in words. */
export const filterTexts = (kind: MediaKind, filters: Filters): string[] => [
  filters.genre ? genreText(kind, filters.genre) : "",
  filters.country ? t(`country.${filters.country}`) : "",
  filters.year ? String(filters.year) : "",
  filters.min > 0 || filters.max < 100 ? `${(filters.min / 10).toFixed(1)}–${(filters.max / 10).toFixed(1)}` : "",
].filter(Boolean);

function Score({ label, value, low, high, onChange, testID }: {
  label: string; value: number; low: number; high: number; onChange: (value: number) => void; testID: string;
}) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center" }}>
      <Text style={{ flex: 1 }}>{t(label, { score: (value / 10).toFixed(1) })}</Text>
      <IconButton icon="minus" label={`${t(label, { score: "" })} −`} testID={`${testID}-less`} disabled={value <= low} onPress={() => onChange(value - STEP)} />
      <IconButton icon="plus" label={`${t(label, { score: "" })} +`} testID={`${testID}-more`} disabled={value >= high} onPress={() => onChange(value + STEP)} />
    </View>
  );
}

export function FilterSheet({ open, kind, filters, onClose, onApply }: {
  open: boolean; kind: MediaKind; filters: Filters; onClose: () => void; onApply: (filters: Filters) => void;
}) {
  const [draft, setDraft] = useState(filters);
  const [year, setYear] = useState("");
  useEffect(() => {
    if (!open) return;
    setDraft(filters);
    setYear(filters.year ? String(filters.year) : "");
  }, [open, filters]);
  const typed = Number(year);
  const wrong = year !== "" && !(typed >= 1888 && typed <= 2100);
  const change = (part: Partial<Filters>) => setDraft({ ...draft, ...part });
  const finish = (value: Filters) => { onApply(value); onClose(); };
  const heading = (key: string) => <Text size="small" tone="soft">{t(key)}</Text>;
  const footer = (
    <>
      <Button label={t("common.clear")} testID="filter-clear" onPress={() => finish(NO_FILTERS)} style={{ flex: 1 }} />
      <Button label={t("common.apply")} kind="main" testID="filter-apply" disabled={wrong} onPress={() => finish({ ...draft, year: typed })} style={{ flex: 1 }} />
    </>
  );
  return (
    <Sheet open={open} title={t("discover.filters")} onClose={onClose} footer={footer}>
      <View style={{ paddingHorizontal: 20, gap: 8 }}>
        {heading("discover.genre")}
        <Choices value={draft.genre} onChange={(genre) => change({ genre })} items={[{ value: 0, label: t("discover.all_genres") }, ...GENRES[kind].map(([value, name]) => ({ value, label: t(`genre.${name}`) }))]} />
        <View style={{ height: 4 }} />
        {heading("discover.country")}
        <Choices value={draft.country} onChange={(country) => change({ country })} items={[{ value: "", label: t("discover.all_countries") }, ...COUNTRIES.map((value) => ({ value, label: t(`country.${value}`) }))]} />
        <View style={{ height: 4 }} />
        <Field label={t("discover.year")} testID="filter-year" placeholder={t("discover.year_placeholder")} value={year} onChangeText={(text) => setYear(text.replace(/\D/g, "").slice(0, 4))} keyboardType="number-pad" />
        <Score label="discover.min_score" testID="filter-min" value={draft.min} low={0} high={draft.max} onChange={(min) => change({ min })} />
        <Score label="discover.max_score" testID="filter-max" value={draft.max} low={draft.min} high={100} onChange={(max) => change({ max })} />
      </View>
    </Sheet>
  );
}
