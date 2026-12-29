import { useMemo, useState } from "react";
import { FlatList, Pressable, ScrollView, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { genresOf, library, nameOf, setEpisode, type LibraryItem, type Show, type Sort } from "../../core/library.ts";
import { metaOf } from "../../core/meta.ts";
import type { MediaKind } from "../../core/records.ts";
import { continueWatching, progressOf, episodesByShow, type NextEpisode } from "../../core/shows.ts";
import { useSession } from "../context.tsx";
import { Icon } from "../icons.tsx";
import { t } from "../i18n.ts";
import { useNav } from "../nav.ts";
import { Button, Chips, Empty, Field, IconButton, Poster, Progress, Row, Screen, Sheet, Text } from "../parts.tsx";
import { RADIUS, SPACE, TOUCH, useTheme } from "../theme.ts";
import { TokenCard } from "./Token.tsx";

const SORTS: Sort[] = ["recent", "custom", "title", "year", "score"];

function Next({ item, width }: { item: NextEpisode; width: number }) {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const name = nameOf(session.store, `tv:${item.id}`);
  const line = t("upcoming.episode_line", { season: item.season, episode: item.episode });
  return (
    <View style={{ width, flexDirection: "row", backgroundColor: colors.panel, borderWidth: colors.frame, borderColor: colors.border, borderRadius: colors.round(RADIUS + 2), overflow: "hidden" }}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${name}, ${line}`} onPress={() => nav.navigate("Title", { kind: "tv", id: item.id })} style={{ flex: 1, flexDirection: "row", gap: 12, padding: 10 }}>
        <Poster path={metaOf(session.store, `tv:${item.id}`)?.poster} name={name} width={62} size="w185" />
        <View style={{ flex: 1, justifyContent: "center", gap: 3 }}>
          <Text size="strong" numberOfLines={1}>{name}</Text>
          <Text size="small" tone="soft" numberOfLines={1}>{line}</Text>
          <Text size="small" tone="muted" numberOfLines={1}>{item.name}</Text>
          <View style={{ marginTop: 5 }}><Progress value={item.watched} total={item.aired} /></View>
        </View>
      </Pressable>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`${name}, ${line}: ${t("episode.mark")}`}
        testID={`next-${item.id}`}
        onPress={() => session.edit((tx) => setEpisode(tx, item.id, item.season, item.episode, true))}
        style={({ pressed }) => ({ width: 58, alignItems: "center", justifyContent: "center", backgroundColor: pressed ? colors.accent : colors.accentSurface })}
      >
        <Icon name="check" color={colors.accent} size={28} />
      </Pressable>
    </View>
  );
}

export function LibraryScreen({ kind }: { kind: MediaKind }) {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const [show, setShow] = useState<Show>("all");
  const [sort, setSort] = useState<Sort>("recent");
  const [genre, setGenre] = useState<number | null>(null);
  const [text, setText] = useState<string | null>(null);
  const [options, setOptions] = useState(false);
  const { store } = session;
  const version = store.version;
  const items = useMemo(
    () => library(store, kind, { show, genre, sort, text: text ?? "" }), [store, version, kind, show, genre, sort, text],
  );
  const next = useMemo(() => (kind === "tv" ? continueWatching(store) : []), [store, version, kind]);
  const own = useMemo(() => (kind === "tv" ? episodesByShow(store) : new Map()), [store, version, kind]);
  const genres = useMemo(() => (options ? genresOf(store, kind) : []), [store, version, kind, options]);
  const anything = useMemo(() => library(store, kind, { show: "all", genre: null, sort: "recent" }).length > 0, [store, version, kind]);

  const gap = 12;
  const columns = Math.max(3, Math.floor((width - SPACE) / 160));
  const cell = Math.floor((width - 2 * SPACE - gap * (columns - 1)) / columns);
  const card = ({ item }: { item: LibraryItem }) => {
    const progress = kind === "tv" ? progressOf(item.meta, own.get(Number(item.media.split(":")[1])) ?? new Map()) : null;
    const done = item.title.status === "WATCHED";
    return (
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`${item.name}${item.title.status ? `, ${t(`status.${item.title.status.toLowerCase()}`)}` : ""}`}
        testID={`card-${item.media}`}
        onPress={() => nav.navigate("Title", { kind, id: Number(item.media.split(":")[1]) })}
        style={({ pressed }) => ({ width: cell, gap: 6, opacity: pressed ? 0.7 : 1 })}
      >
        <View>
          <Poster path={item.meta?.poster} name={item.name} width={cell} />
          {done ? (
            <View style={{ position: "absolute", right: 6, top: 6, width: 26, height: 26, borderRadius: 13, backgroundColor: colors.accent, alignItems: "center", justifyContent: "center" }}>
              <Icon name="check" color={colors.accentText} size={17} />
            </View>
          ) : null}
        </View>
        {progress && !done && progress.aired > 0 && progress.watched > 0 ? <Progress value={progress.watched} total={progress.aired} /> : null}
        <Text size="small" numberOfLines={2} style={{ fontWeight: "600" }}>{item.name}</Text>
      </Pressable>
    );
  };

  const { fill, offline, token, ready } = session.status;
  const header = (
    <View style={{ gap: SPACE }}>
      <View style={{ flexDirection: "row", alignItems: "center", paddingLeft: SPACE, paddingRight: 6, paddingTop: insets.top + 8 }}>
        <Text size="hero" accessibilityRole="header" style={{ flex: 1 }}>{t(kind === "tv" ? "nav.shows" : "nav.movies")}</Text>
        {anything ? (
          <>
            <IconButton icon="search" label={t("common.search")} selected={text !== null} color={text === null ? colors.textSoft : colors.accent} onPress={() => setText(text === null ? "" : null)} />
            <IconButton icon="sort" label={t("library.sort")} color={genre === null ? colors.textSoft : colors.accent} onPress={() => setOptions(true)} />
          </>
        ) : <View style={{ height: TOUCH }} />}
      </View>
      {ready && token !== "ok" ? <View style={{ paddingHorizontal: SPACE }}><TokenCard /></View> : null}
      {fill ? <Text size="small" tone="muted" style={{ paddingHorizontal: SPACE }}>{t("server.filling", fill)}</Text> : offline ? (
        <Text size="small" tone="warning" style={{ paddingHorizontal: SPACE }}>{t("phone.offline")}</Text>
      ) : null}
      {next.length && text === null && show === "all" && genre === null ? (
        <View style={{ gap: 10 }}>
          <Text size="title" accessibilityRole="header" style={{ paddingHorizontal: SPACE }}>{t("library.continue")}</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 12, paddingHorizontal: SPACE }}>
            {next.slice(0, 20).map((item) => <Next key={item.id} item={item} width={Math.min(330, width - 2 * SPACE - 24)} />)}
          </ScrollView>
        </View>
      ) : null}
      {anything ? (
        <Chips<Show>
          value={show}
          onChange={setShow}
          items={[
            { value: "all", label: t("common.all") },
            ...(kind === "tv" ? [{ value: "WATCHING" as const, label: t("status.watching") }] : []),
            { value: "PLANNED", label: t("status.planned") },
            ...(kind === "movie" ? [{ value: "WATCHING" as const, label: t("status.watching") }] : []),
            { value: "WATCHED", label: t("status.watched") },
            { value: "favorites", label: t("phone.favorites") },
          ]}
        />
      ) : null}
      {text !== null ? (
        <View style={{ paddingHorizontal: SPACE }}>
          <Field label={t("common.search")} value={text} onChangeText={setText} autoFocus autoCorrect={false} returnKeyType="search" />
        </View>
      ) : null}
    </View>
  );

  return (
    <Screen>
      <FlatList
        key={columns}
        testID={`library-${kind}`}
        data={items}
        numColumns={columns}
        keyExtractor={(item) => item.media}
        renderItem={card}
        ListHeaderComponent={header}
        ListEmptyComponent={
          anything ? <Empty title={t("search.no_results")} /> : (
            <Empty title={t(kind === "tv" ? "library.empty_shows" : "library.empty_movies")} detail={t("phone.add_first")}>
              <Button label={t("phone.find")} kind="main" icon="search" onPress={() => (nav as unknown as { navigate(to: string, options: object): void }).navigate("Tabs", { screen: "Search" })} />
            </Empty>
          )
        }
        columnWrapperStyle={{ gap, paddingHorizontal: SPACE }}
        contentContainerStyle={{ gap: SPACE, paddingBottom: 24 }}
        keyboardShouldPersistTaps="handled"
        initialNumToRender={12}
        windowSize={7}
      />
      <Sheet open={options} title={t("library.sort")} onClose={() => setOptions(false)}>
        {SORTS.map((value) => (
          <Row key={value} title={t(`library.sort_${value}`)} tone={value === sort ? "accent" : "text"} onPress={() => { setSort(value); setOptions(false); }} right={value === sort ? <Icon name="check" color={colors.accent} /> : <View />} />
        ))}
        {genres.length ? (
          <View style={{ gap: 10, paddingVertical: 12 }}>
            <Text size="title" style={{ paddingHorizontal: 20 }}>{t("library.filter_genre")}</Text>
            <Chips value={String(genre ?? "")} onChange={(value) => { setGenre(value ? Number(value) : null); setOptions(false); }} items={[{ value: "", label: t("common.all") }, ...genres.map(([id, name]) => ({ value: String(id), label: name }))]} />
          </View>
        ) : null}
      </Sheet>
    </Screen>
  );
}
