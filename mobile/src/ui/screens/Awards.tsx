import type { RouteProp } from "@react-navigation/native";
import { useDeferredValue, useMemo, useState, type ReactNode } from "react";
import { FlatList, Pressable, Switch, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import {
  AWARD_KINDS, EVERYTHING, GROUP_PREFIX, initials, localized, type AwardRecord, type AwardsCatalog, type AwardsQuery, type Label,
} from "../../core/awards.ts";
import { putCard } from "../../core/fill.ts";
import { setStatus } from "../../core/library.ts";
import { titleOf, type MediaKind } from "../../core/records.ts";
import { STEPS } from "../../core/wikidata.ts";
import { useSession } from "../context.tsx";
import { Icon } from "../icons.tsx";
import { dateText, language, t } from "../i18n.ts";
import { useNav, type Screens } from "../nav.ts";
import { Button, Card, Chips, Choices, Empty, Group, IconButton, Page, Row, SearchBox, Sheet, Text } from "../parts.tsx";
import { SPACE, useTheme } from "../theme.ts";

const SHORT_LIST = 12;
const label = (value: Label | undefined | null): string => localized(value, language());

function countryText(code: string | null | undefined): string {
  if (!code) return t("awards.international");
  return [`country.${code}`, `awards.country.${code}`].map((key) => (t(key) === key ? "" : t(key))).find(Boolean) ?? code;
}

const categoryText = (catalog: AwardsCatalog, value: string): string =>
  !value ? t("awards.all_categories")
    : value.startsWith(GROUP_PREFIX) ? t(`awards.group.${value.slice(GROUP_PREFIX.length)}`) : label(catalog.category(value)?.name);

function Facts({ rows }: { rows: [key: string, value: string][] }) {
  return (
    <View style={{ gap: 6 }}>
      {rows.filter(([, value]) => value).map(([key, value]) => (
        <View key={key} style={{ flexDirection: "row", gap: 12 }}>
          <Text size="small" tone="muted" style={{ width: 96 }}>{t(key)}</Text>
          <Text size="small" style={{ flex: 1 }}>{value}</Text>
        </View>
      ))}
    </View>
  );
}

/** The data that comes with the app is only a sample; this fetches the rest. */
function DataCard({ catalog }: { catalog: AwardsCatalog }) {
  const session = useSession();
  const { step, message } = session.status.awards;
  return (
    <Card>
      <Text size="strong">{t(catalog.sample ? "awards.update.sample_data" : "awards.update.title")}</Text>
      {catalog.sample ? null : <Text size="small" tone="soft">{t("awards.update.last", { date: dateText(catalog.generated), count: catalog.records.length })}</Text>}
      <Text size="small" tone="muted">{t("awards.update.help")}</Text>
      {step || message ? <Text size="small" tone={step ? "accent" : "warning"} testID="awards-update-state" accessibilityLiveRegion="polite">{step ? t("awards.update.step", { step, total: STEPS }) : t(message)}</Text> : null}
      {step ? <Button label={t("awards.update.stop")} onPress={() => session.stopAwards()} />
        : <Button label={t("awards.update.button")} kind={catalog.sample ? "main" : "plain"} testID="awards-update" onPress={() => void session.updateAwards()} />}
    </Card>
  );
}

type Step = "main" | "award" | "category" | "data";

function AwardFilters({ open, catalog, query, onClose, onChange }: {
  open: boolean; catalog: AwardsCatalog; query: AwardsQuery; onClose: () => void; onChange: (part: Partial<AwardsQuery>) => void;
}) {
  const colors = useTheme();
  const [step, setStep] = useState<Step>("main");
  const close = () => { setStep("main"); onClose(); };
  const pick = (part: Partial<AwardsQuery>) => { onChange(part); setStep("main"); };
  const chooseAward = (award: string) => {
    const media = award ? catalog.mediaOf(award) : [query.media];
    pick({ award, category: "", media: media.includes(query.media) ? query.media : media[0] ?? "movie" });
  };
  const option = (key: string, title: string, on: boolean, onPress: () => void, detail?: string) => (
    <Row key={key} title={title} detail={detail} tone={on ? "accent" : "text"} testID={`option-${key}`} right={on ? <Icon name="check" color={colors.accent} /> : <View />} onPress={onPress} />
  );
  const back = <Row icon="back" title={t("discover.filters")} right={<View />} onPress={() => setStep("main")} />;
  let body: ReactNode;
  if (step === "award") {
    body = (
      <>
        {back}
        {option("all", t("awards.all_awards"), !query.award, () => chooseAward(""))}
        {catalog.groups().map(([key, awards]) => (
          <View key={key}>
            <Text size="small" tone="muted" accessibilityRole="header" style={{ paddingHorizontal: SPACE, paddingTop: 12 }}>{t(`awards.region.${key}`)}</Text>
            {awards.map((award) => option(award.id, label(award.name), query.award === award.id, () => chooseAward(award.id), countryText(award.country)))}
          </View>
        ))}
      </>
    );
  } else if (step === "category") {
    body = (
      <>
        {back}
        {["", ...catalog.categoriesFor(query.award, query.media)].map((value) => option(value || "all", categoryText(catalog, value), query.category === value, () => pick({ category: value })))}
      </>
    );
  } else if (step === "data") {
    body = <>{back}<DataCard catalog={catalog} /></>;
  } else {
    body = (
      <>
        <Row title={t("awards.award")} detail={query.award ? label(catalog.award(query.award)?.name) : t("awards.all_awards")} testID="choose-award" onPress={() => setStep("award")} />
        <Row title={t("awards.category")} detail={categoryText(catalog, query.category)} testID="choose-category" onPress={() => setStep("category")} />
        <View style={{ paddingHorizontal: SPACE, gap: 8, paddingTop: 6 }}>
          <Text size="small" tone="soft">{t("awards.kind_label")}</Text>
          <Choices value={query.kind} onChange={(kind) => onChange({ kind })} items={[{ value: "", label: t("awards.kind_all") }, ...AWARD_KINDS.map((value) => ({ value: value as string, label: t(`awards.kind.${value}`) }))]} />
          <Text size="small" tone="soft" style={{ paddingTop: 6 }}>{t("awards.result_label")}</Text>
          <Choices value={query.nominees ? "all" : "winners"} onChange={(value) => onChange({ nominees: value === "all" })} items={[{ value: "winners", label: t("awards.results_winners") }, { value: "all", label: t("awards.results_all") }]} />
          <View style={{ flexDirection: "row", alignItems: "center", minHeight: 52 }}>
            <Text style={{ flex: 1 }}>{t("awards.hide_watched")}</Text>
            <Switch testID="hide-watched" accessibilityLabel={t("awards.hide_watched")} value={query.hideWatched} onValueChange={(hideWatched) => onChange({ hideWatched })} trackColor={{ true: colors.accent, false: colors.border }} thumbColor={colors.text} />
          </View>
        </View>
        {catalog.sample ? null : <Row title={t("awards.update.title")} detail={t("awards.update.last", { date: dateText(catalog.generated), count: catalog.records.length })} testID="awards-data" onPress={() => setStep("data")} />}
      </>
    );
  }
  const title = { main: "discover.filters", award: "awards.award", category: "awards.category", data: "awards.update.title" }[step];
  const footer = step !== "main" ? undefined : (
    <>
      <Button label={t("common.clear")} testID="awards-clear" onPress={() => { onChange({ ...EVERYTHING, media: query.media }); close(); }} style={{ flex: 1 }} />
      <Button label={t("common.close")} kind="main" testID="awards-done" onPress={close} style={{ flex: 1 }} />
    </>
  );
  return <Sheet open={open} title={t(title)} onClose={close} footer={footer}>{body}</Sheet>;
}

export function AwardsScreen() {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const insets = useSafeAreaInsets();
  const [query, setQuery] = useState<AwardsQuery>(EVERYTHING);
  const [filtering, setFiltering] = useState(false);
  const [round, setRound] = useState(-1);
  const catalog = session.awards();
  const { store } = session;
  const watched = useMemo(() => session.watched(), [session, store.version]);
  // Typing stays smooth while a long list is searched.
  const wanted = useDeferredValue(query);
  const rows = useMemo(() => catalog.query(wanted, watched), [catalog, wanted, watched]);
  const picks = round < 0 ? [] : catalog.picks(rows, watched, round);
  const change = (part: Partial<AwardsQuery>) => { setRound(-1); setQuery((before) => ({ ...before, ...part })); };
  const setMedia = (media: MediaKind) => change({ media, ...(catalog.categoriesFor(query.award, media).includes(query.category) ? {} : { category: "" }) });
  const active = [query.award, query.category, query.kind, query.nominees, query.hideWatched].filter(Boolean).length;
  const award = catalog.award(query.award);
  const open = (record: AwardRecord) => nav.navigate("Award", { id: record.id });

  const row = ({ item, index }: { item: AwardRecord; index: number }) => {
    const title = label(item.title);
    const name = item.person || title;
    const winner = item.result === "winner";
    return (
      <View>
        {rows[index - 1]?.year !== item.year ? <Text size="title" accessibilityRole="header" style={{ paddingHorizontal: SPACE, paddingTop: 14, paddingBottom: 4 }}>{item.year}</Text> : null}
        <Pressable accessibilityRole="button" testID={`award-${index}`} onPress={() => open(item)} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 14, paddingHorizontal: SPACE, paddingVertical: 8, opacity: pressed ? 0.7 : 1 })}>
          <View style={{ width: 44, height: 44, borderRadius: item.person ? 22 : 10, backgroundColor: winner ? colors.accentSurface : colors.elevated, alignItems: "center", justifyContent: "center" }}>
            <Text size="strong" tone={winner ? "accent" : "muted"} accessible={false}>{initials(name)}</Text>
          </View>
          <View style={{ flex: 1, gap: 1 }}>
            <Text size="strong" numberOfLines={2}>{name}</Text>
            {item.person ? <Text size="small" tone="soft" numberOfLines={1}>{title}</Text> : null}
            <Text size="small" tone="muted" numberOfLines={2}>{`${label(catalog.award(item.award)?.name)} · ${label(catalog.category(item.category)?.name)}`}</Text>
            {query.nominees || watched.has(item) ? (
              <Text size="small" tone={winner ? "accent" : "muted"}>{[query.nominees ? t(winner ? "awards.result_winner" : "awards.result_nominee") : "", watched.has(item) ? t("awards.watched_tag") : ""].filter(Boolean).join(" · ")}</Text>
            ) : null}
          </View>
          <Icon name="next" color={colors.textMuted} size={20} />
        </Pressable>
      </View>
    );
  };

  const header = (
    <View style={{ gap: 10, paddingTop: 4 }}>
      <SearchBox testID="awards-search" label={t("awards.search")} value={query.text} onChange={(text) => change({ text })} />
      <View style={{ flexDirection: "row", alignItems: "center", paddingRight: SPACE }}>
        <View style={{ flex: 1 }}>
          <Chips<MediaKind> value={query.media} onChange={setMedia} items={catalog.mediaOf(query.award).map((value) => ({ value, label: t(value === "movie" ? "common.movies" : "common.shows") }))} />
        </View>
        <Button small icon="sort" testID="awards-filters" label={`${t("discover.filters")}${active ? ` · ${active}` : ""}`} selected={active > 0} onPress={() => setFiltering(true)} style={{ minHeight: 40, paddingVertical: 6, paddingHorizontal: 12 }} />
      </View>
      {catalog.sample || session.status.awards.step ? <View style={{ paddingHorizontal: SPACE }}><DataCard catalog={catalog} /></View> : null}
      {award ? (
        <View style={{ paddingHorizontal: SPACE }}>
          <Card>
            <Text size="strong">{t("awards.about", { name: label(award.name) })}</Text>
            <Facts rows={[
              ["awards.fact.country", countryText(award.country)], ["awards.fact.kind", t(`awards.kind.${award.kind}`)],
              ["awards.fact.first", award.first_year ? t("awards.since", { year: award.first_year }) : ""], ["awards.fact.when", label(award.schedule)],
            ]} />
            {label(award.note) ? <Text size="small" tone="soft">{label(award.note)}</Text> : null}
          </Card>
        </View>
      ) : null}
      {picks.length ? (
        <View style={{ paddingHorizontal: SPACE }}>
          <Card>
            <View style={{ flexDirection: "row", alignItems: "center" }}>
              <Text size="strong" style={{ flex: 1 }}>{t("awards.picks_title")}</Text>
              <IconButton icon="close" label={t("awards.close")} onPress={() => setRound(-1)} />
            </View>
            {picks.map((record) => <Button key={record.id} label={`${label(record.title)} · ${label(catalog.award(record.award)?.name)} ${record.year}`} onPress={() => open(record)} />)}
          </Card>
        </View>
      ) : null}
      {rows.length ? (
        <View style={{ flexDirection: "row", alignItems: "center", paddingLeft: SPACE, paddingRight: 4 }}>
          <Text size="small" tone="muted" testID="awards-count" style={{ flex: 1 }}>{t("awards.count", { count: rows.length })}</Text>
          <Button kind="quiet" small label={t(round < 0 ? "awards.suggest" : "awards.suggest_again")} testID="awards-suggest" onPress={() => setRound(round + 1)} style={{ minHeight: 40, paddingVertical: 4, paddingHorizontal: 12 }} />
        </View>
      ) : null}
    </View>
  );

  return (
    <View style={{ flex: 1, backgroundColor: colors.background }}>
      <FlatList
        testID="awards-page"
        data={rows}
        keyExtractor={(record) => record.id}
        renderItem={row}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        ListHeaderComponent={header}
        ListEmptyComponent={<Empty title={t("awards.empty")} detail={t("awards.empty_hint")} />}
        ListFooterComponent={
          <Text size="small" tone="muted" style={{ padding: SPACE }}>{t("awards.source")}</Text>
        }
        contentContainerStyle={{ paddingBottom: insets.bottom + 16 }}
      />
      <AwardFilters open={filtering} catalog={catalog} query={query} onClose={() => setFiltering(false)} onChange={change} />
    </View>
  );
}

export function AwardScreen({ route }: { route: RouteProp<Screens, "Award"> }) {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const [busy, setBusy] = useState<"open" | "add" | null>(null);
  const [problem, setProblem] = useState("");
  const catalog = session.awards();
  const record = catalog.record(route.params.id);
  // A new download may have dropped it.
  if (!record) return <Page><Empty title={t("awards.empty")} /></Page>;

  const title = label(record.title);
  const category = catalog.category(record.category);
  const original = record.title.original ?? "";
  const sub = record.person
    ? t(category?.group === "director" ? "awards.sub_director" : record.media === "tv" ? "awards.sub_role_tv" : "awards.sub_role", { title })
    : original && original !== title ? t("awards.sub_original", { original }) : "";
  const nominees = catalog.nominees(record);
  // Festivals only name winners, so the rest of that evening says more.
  const festival = nominees.length <= 1;
  const others = catalog.others(record);
  const run = async (action: "open" | "add") => {
    if (busy) return;
    setBusy(action);
    setProblem("");
    const card = await session.awardCard(record);
    setBusy(null);
    if (typeof card === "string") {
      setProblem(card);
      return;
    }
    const media = `${card.kind}:${card.id}`;
    if (action === "open") {
      session.store.write((tx) => putCard(tx, card));
      if (nav.isFocused()) nav.navigate("Title", { kind: card.kind, id: card.id });
      return;
    }
    session.edit((tx) => {
      putCard(tx, card);
      // A title that is already followed keeps its status.
      if (titleOf(tx, media).status === null) setStatus(tx, media, "PLANNED");
    });
    session.notify("phone.added");
  };
  const line = (row: AwardRecord, heading: string, detail?: string) => (
    <Row
      key={row.id} title={heading} detail={detail} tone={row.id === record.id ? "accent" : "text"}
      right={<Text size="small" tone={row.result === "winner" ? "accent" : "muted"}>{t(row.result === "winner" ? "awards.result_winner" : "awards.result_nominee")}</Text>}
      onPress={() => { if (row.id !== record.id) (nav as unknown as { push(name: "Award", params: Screens["Award"]): void }).push("Award", { id: row.id }); }}
    />
  );
  const nameOf = (row: AwardRecord) => (row.person ? `${row.person} · ${label(row.title)}` : label(row.title));

  return (
    <Page testID="award-page">
      <View style={{ gap: 4 }}>
        <Text size="small" tone="accent" style={{ fontWeight: "600" }}>{label(catalog.award(record.award)?.name)}</Text>
        <Text size="hero" accessibilityRole="header">{record.person || title}</Text>
        {sub ? <Text tone="soft">{sub}</Text> : null}
      </View>
      <Card>
        <Facts rows={[
          ["awards.fact.ceremony", label(record.ceremony) || String(record.year)], ["awards.fact.date", dateText(record.date || String(record.year))],
          ["awards.fact.category", label(category?.name)], ["awards.fact.result", t(record.result === "winner" ? "awards.result_winner" : "awards.result_nominee")],
        ]} />
      </Card>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
        <Button small kind="main" label={t(record.media === "tv" ? "awards.open_tv" : "awards.open_movie")} testID="award-open" busy={busy === "open"} disabled={busy === "add"} onPress={() => void run("open")} style={{ flexGrow: 1 }} />
        <Button small label={t("detail.add_library")} testID="award-add" busy={busy === "add"} disabled={busy === "open"} onPress={() => void run("add")} style={{ flexGrow: 1 }} />
      </View>
      {problem ? <Text tone="danger" accessibilityRole="alert">{t(problem)}</Text> : null}
      {(festival ? catalog.ceremony(record) : nominees).length ? (
        <>
          <Text size="title" accessibilityRole="header">{t(festival ? "awards.same_ceremony" : "awards.nominees")}</Text>
          <Group>
            {festival ? catalog.ceremony(record).slice(0, SHORT_LIST).map((row) => line(row, nameOf(row), label(catalog.category(row.category)?.name)))
              : nominees.slice(0, SHORT_LIST).map((row) => line(row, row.person || label(row.title), row.person ? label(row.title) : undefined))}
          </Group>
        </>
      ) : null}
      {others.length ? (
        <>
          <Text size="title" accessibilityRole="header">{t("awards.others")}</Text>
          <Group>
            {others.slice(0, SHORT_LIST).map((row) => line(row, `${label(catalog.award(row.award)?.name)} · ${row.year}`, `${label(catalog.category(row.category)?.name)}${row.person ? ` · ${label(row.title)}` : ""}`))}
          </Group>
        </>
      ) : null}
      <Text size="small" style={{ color: colors.textMuted }}>{t("awards.source")}</Text>
    </Page>
  );
}
