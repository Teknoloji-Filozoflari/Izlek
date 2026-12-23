import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import type { Card, Person } from "../../core/meta.ts";
import { titleOf, type MediaKind } from "../../core/records.ts";
import { NO_FILTERS, type Filters, type Role, type TmdbCode } from "../../core/tmdb.ts";
import { useSession } from "../context.tsx";
import { Icon } from "../icons.tsx";
import { t } from "../i18n.ts";
import { useNav } from "../nav.ts";
import { Button, Chips, Empty, Poster, SearchBox, Text } from "../parts.tsx";
import { SPACE, useTheme } from "../theme.ts";
import { FilterSheet, filterTexts } from "./Filters.tsx";
import { Result } from "./Result.tsx";
import { TokenCard } from "./Token.tsx";

const WAIT_MS = 400;
type Mode = "title" | Role;

/** Titles by name, popular ones by filter, or people by name. */
export function SearchScreen() {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const insets = useSafeAreaInsets();
  const [kind, setKind] = useState<MediaKind>("tv");
  const [mode, setMode] = useState<Mode>("title");
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [filtering, setFiltering] = useState(false);
  const [text, setText] = useState("");
  const [found, setFound] = useState<(Card | Person)[] | null>(null);
  const [page, setPage] = useState({ number: 1, more: false });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<TmdbCode | null>(null);
  // Answers of an older question are dropped.
  const question = useRef(0);
  const words = text.trim();
  const exploring = mode === "title" && words === "";
  const active = filterTexts(kind, filters);

  const ask = useCallback(async (number: number) => {
    const mine = (question.current += 1);
    setBusy(true);
    const answer = mode !== "title" ? await session.people(words, mode)
      : words ? await session.search(kind, words, number) : await session.discover(kind, filters, number);
    if (mine !== question.current) return;
    setBusy(false);
    if (typeof answer === "string") {
      setProblem(answer);
      return;
    }
    setProblem(null);
    const { items, more } = Array.isArray(answer) ? { items: answer, more: false } : { items: answer.cards, more: answer.more };
    setFound((before) => {
      const kept: (Card | Person)[] = number === 1 ? [] : before ?? [];
      const known = new Set(kept.map((item) => item.id));
      return [...kept, ...items.filter((item) => !known.has(item.id))];
    });
    setPage({ number, more });
  }, [session, kind, words, mode, filters]);

  // Someone's titles are chosen by kind on their own page.
  const asked = mode === "title" ? kind : "";
  useEffect(() => {
    question.current += 1;
    setBusy(false);
    setFound(null);
    setProblem(null);
    if ((!exploring && words.length < 2) || session.status.token !== "ok") return;
    const timer = setTimeout(() => void ask(1), exploring ? 0 : WAIT_MS);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [words, asked, mode, filters, session.status.token]);

  const row = ({ item }: { item: Card | Person }) => {
    if ("kind" in item) return exploring && titleOf(session.store, `${item.kind}:${item.id}`).dismissed ? null : <Result card={item} />;
    return (
      <Pressable accessibilityRole="button" testID={`person-${item.id}`} onPress={() => nav.navigate("Person", { id: item.id, name: item.name, role: mode === "director" ? "director" : "actor", kind })} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 14, paddingHorizontal: SPACE, paddingVertical: 8, opacity: pressed ? 0.7 : 1 })}>
        <Poster path={item.photo} name={item.name} width={48} size="w185" />
        <View style={{ flex: 1, gap: 2 }}>
          <Text size="strong" numberOfLines={1}>{item.name}</Text>
          {item.role ? <Text size="small" tone="muted" numberOfLines={2}>{item.role}</Text> : null}
        </View>
        <Icon name="next" color={colors.textMuted} size={20} />
      </Pressable>
    );
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.background, paddingTop: insets.top + 8 }}>
      <View style={{ gap: 10, paddingBottom: 10 }}>
        <SearchBox testID="search" label={t(mode === "title" ? "search.placeholder" : "phone.person_name")} value={text} onChange={setText} />
        <Chips<Mode> value={mode} onChange={setMode} items={[{ value: "title", label: t("search.by_title") }, { value: "actor", label: t("search.by_actor") }, { value: "director", label: t("search.by_director") }]} />
        {mode === "title" ? (
          <View style={{ flexDirection: "row", alignItems: "center", paddingRight: SPACE }}>
            <View style={{ flex: 1 }}>
              <Chips<MediaKind> value={kind} onChange={(value) => { setKind(value); setFilters({ ...filters, genre: 0 }); }} items={[{ value: "tv", label: t("common.shows") }, { value: "movie", label: t("common.movies") }]} />
            </View>
            <Button small icon="sort" testID="filters" label={`${t("discover.filters")}${exploring && active.length ? ` · ${active.length}` : ""}`} selected={exploring && active.length > 0} onPress={() => setFiltering(true)} style={{ minHeight: 40, paddingVertical: 6, paddingHorizontal: 12 }} />
          </View>
        ) : null}
      </View>
      <FlatList<Card | Person>
        testID="search-results"
        data={found ?? []}
        keyExtractor={(item) => String(item.id)}
        renderItem={row}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        onEndReached={() => { if (page.more && !busy && !problem) void ask(page.number + 1); }}
        ListHeaderComponent={
          session.status.ready && session.status.token !== "ok" ? <View style={{ padding: SPACE }}><TokenCard /></View>
            : exploring && found?.length ? <Text size="small" tone="muted" style={{ paddingHorizontal: SPACE, paddingBottom: 4 }}>{[t("phone.popular"), ...active].join(" · ")}</Text> : null
        }
        ListEmptyComponent={
          busy || problem || session.status.token !== "ok" ? null
            : !exploring && words.length < 2 ? <Empty title={t("phone.find")} detail={t("search.min_chars")} />
              : found ? <Empty title={t("search.no_results")} /> : null
        }
        ListFooterComponent={
          problem && problem !== "token" ? (
            <Empty title={t("search.failed")} detail={problem === "network" ? t("errors.network") : t("errors.generic_detail")}>
              <Button label={t("common.retry")} onPress={() => void ask(found?.length ? page.number + 1 : 1)} />
            </Empty>
          ) : busy ? <ActivityIndicator color={colors.accent} style={{ padding: 24 }} /> : null
        }
        contentContainerStyle={{ paddingBottom: 24 }}
      />
      {/* TMDb cannot filter a search by name, so filters start a new list. */}
      <FilterSheet open={filtering} kind={kind} filters={filters} onClose={() => setFiltering(false)} onApply={(value) => { setText(""); setFilters(value); }} />
    </View>
  );
}
