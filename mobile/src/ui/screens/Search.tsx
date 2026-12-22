import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import type { Card } from "../../core/meta.ts";
import { titleOf, type MediaKind } from "../../core/records.ts";
import type { TmdbCode } from "../../core/tmdb.ts";
import { putCard } from "../../core/fill.ts";
import { useSession } from "../context.tsx";
import { Icon } from "../icons.tsx";
import { t } from "../i18n.ts";
import { useNav } from "../nav.ts";
import { Button, Chips, Empty, IconButton, Poster, Text } from "../parts.tsx";
import { RADIUS, SPACE, TOUCH, useTheme } from "../theme.ts";
import { TokenCard } from "./Token.tsx";

const WAIT_MS = 400;

export function SearchScreen() {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const insets = useSafeAreaInsets();
  const [kind, setKind] = useState<MediaKind>("tv");
  const [text, setText] = useState("");
  const [cards, setCards] = useState<Card[] | null>(null);
  const [page, setPage] = useState({ number: 1, more: false });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<TmdbCode | null>(null);
  // Answers of an older question are dropped.
  const question = useRef(0);
  const words = text.trim();

  const ask = useCallback(async (number: number) => {
    const mine = (question.current += 1);
    setBusy(true);
    const found = await session.search(kind, words, number);
    if (mine !== question.current) return;
    setBusy(false);
    if (typeof found === "string") {
      setProblem(found);
      return;
    }
    setProblem(null);
    setCards((before) => {
      const kept = number === 1 ? [] : before ?? [];
      const known = new Set(kept.map((card) => card.id));
      return [...kept, ...found.cards.filter((card) => !known.has(card.id))];
    });
    setPage({ number, more: found.more });
  }, [session, kind, words]);

  useEffect(() => {
    question.current += 1;
    setBusy(false);
    setCards(null);
    setProblem(null);
    if (words.length < 2 || session.status.token !== "ok") return;
    const timer = setTimeout(() => void ask(1), WAIT_MS);
    return () => clearTimeout(timer);
  }, [words, kind, session.status.token, ask]);

  const open = (card: Card) => {
    session.store.write((tx) => putCard(tx, card));
    nav.navigate("Title", { kind: card.kind, id: card.id });
  };
  const row = ({ item }: { item: Card }) => {
    const { status } = titleOf(session.store, `${item.kind}:${item.id}`);
    return (
      <View style={{ flexDirection: "row", alignItems: "center", paddingRight: 8 }}>
        <Pressable accessibilityRole="button" testID={`result-${item.id}`} onPress={() => open(item)} style={({ pressed }) => ({ flex: 1, flexDirection: "row", gap: 14, paddingLeft: SPACE, paddingVertical: 8, opacity: pressed ? 0.7 : 1 })}>
          <Poster path={item.poster} name={item.title} width={56} size="w185" />
          <View style={{ flex: 1, justifyContent: "center", gap: 2 }}>
            <Text size="strong" numberOfLines={2}>{item.title}</Text>
            {item.localTitle ? <Text size="small" tone="soft" numberOfLines={1}>{item.localTitle}</Text> : null}
            <Text size="small" tone="muted">{[item.year, item.vote ? `TMDb ${item.vote.toFixed(1)}` : ""].filter(Boolean).join(" · ")}</Text>
            {status ? <Text size="small" tone="accent">{t(`status.${status.toLowerCase()}`)}</Text> : null}
          </View>
        </Pressable>
        {status ? <View style={{ width: TOUCH, alignItems: "center" }}><Icon name="check" color={colors.accent} /></View> : (
          <IconButton icon="plus" color={colors.accent} testID={`add-${item.id}`} label={`${item.title}: ${t("detail.add_library")}`} onPress={() => session.add(item, "PLANNED")} />
        )}
      </View>
    );
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.background, paddingTop: insets.top + 8 }}>
      <View style={{ gap: 12, paddingBottom: 12 }}>
        <View style={{ marginHorizontal: SPACE, flexDirection: "row", alignItems: "center", backgroundColor: colors.surface, borderRadius: RADIUS, borderWidth: 1, borderColor: colors.border, paddingLeft: 14 }}>
          <Icon name="search" color={colors.textMuted} size={20} />
          <TextInput
            testID="search"
            accessibilityLabel={t("search.placeholder")}
            placeholder={t("search.placeholder")}
            placeholderTextColor={colors.textMuted}
            value={text}
            onChangeText={setText}
            autoCorrect={false}
            returnKeyType="search"
            style={{ flex: 1, minWidth: 0, minHeight: 52, paddingHorizontal: 12, fontSize: 17, color: colors.text }}
          />
          {text ? <IconButton icon="close" label={t("common.clear")} onPress={() => setText("")} /> : null}
        </View>
        <Chips<MediaKind> value={kind} onChange={setKind} items={[{ value: "tv", label: t("common.shows") }, { value: "movie", label: t("common.movies") }]} />
      </View>
      <FlatList
        data={cards ?? []}
        keyExtractor={(item) => String(item.id)}
        renderItem={row}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        onEndReached={() => { if (page.more && !busy && !problem) void ask(page.number + 1); }}
        ListHeaderComponent={session.status.ready && session.status.token !== "ok" ? <View style={{ padding: SPACE }}><TokenCard /></View> : null}
        ListEmptyComponent={
          busy || problem || session.status.token !== "ok" ? null
            : words.length < 2 ? <Empty title={t("phone.find")} detail={t("search.min_chars")} />
              : cards ? <Empty title={t("search.no_results")} /> : null
        }
        ListFooterComponent={
          problem && problem !== "token" ? (
            <Empty title={t("search.failed")} detail={problem === "network" ? t("errors.network") : t("errors.generic_detail")}>
              <Button label={t("common.retry")} onPress={() => void ask(cards?.length ? page.number + 1 : 1)} />
            </Empty>
          ) : busy ? <ActivityIndicator color={colors.accent} style={{ padding: 24 }} /> : null
        }
        contentContainerStyle={{ paddingBottom: 24 }}
      />
    </View>
  );
}
