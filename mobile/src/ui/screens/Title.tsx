import type { RouteProp } from "@react-navigation/native";
import { Image } from "expo-image";
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FlatList, Linking, Pressable, ScrollView, TextInput, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import type { Obj } from "../../core/json.ts";
import { localDay } from "../../core/json.ts";
import {
  allLists, createList, mediaOf, nameOf, NameError, setEpisode, setEpisodeFavorite, setFavorite, setInList, setNote, setRating, setStatus,
} from "../../core/library.ts";
import { metaOf, type Card as MediaCard, type Detail, type Person, type SeasonMeta } from "../../core/meta.ts";
import { NOTE_LIMIT, titleOf, type Status } from "../../core/records.ts";
import { episodesByShow, knownEpisodes, progressOf, type Known } from "../../core/shows.ts";
import { putCard } from "../../core/fill.ts";
import { imageUrl } from "../../core/tmdb.ts";
import { useSession } from "../context.tsx";
import { dayText, t } from "../i18n.ts";
import { Icon, type IconName } from "../icons.tsx";
import { useNav, type Screens } from "../nav.ts";
import { Button, Confirm, Field, IconButton, Poster, Progress, Ring, Row, Sheet, Text } from "../parts.tsx";
import { RADIUS, SPACE, TOUCH, useTheme } from "../theme.ts";

const STATUSES: Status[] = ["PLANNED", "WATCHING", "WATCHED"];
const NOTE_WAIT_MS = 800;
/** Lower than TOUCH so that the episodes start sooner. */
const COMPACT = 42;

const minutesText = (minutes: number): string =>
  minutes < 60 ? t("episode.minutes", { n: minutes }) : t("episode.duration_hm", { h: Math.floor(minutes / 60), m: minutes % 60 });

/** Kept while typing, saved after a pause and when the page is left. */
function Note({ media }: { media: string }) {
  const session = useSession();
  const colors = useTheme();
  const saved = titleOf(session.store, media).note;
  const [draft, setDraft] = useState<string | null>(null);
  const [active, setActive] = useState(false);
  const latest = useRef<string | null>(null);
  const save = useCallback(() => {
    const text = latest.current;
    if (text === null) return;
    latest.current = null;
    session.edit((tx) => setNote(tx, media, text));
  }, [session, media]);
  useEffect(() => {
    if (draft === null) return;
    const timer = setTimeout(save, NOTE_WAIT_MS);
    return () => clearTimeout(timer);
  }, [draft, save]);
  useEffect(() => save, [save]);
  return (
    <TextInput
      testID="note"
      accessibilityLabel={t("server.field_note")}
      placeholder={t("server.field_note")}
      placeholderTextColor={colors.textMuted}
      value={draft ?? saved}
      onChangeText={(text) => { latest.current = text; setDraft(text); }}
      onFocus={() => setActive(true)}
      onBlur={() => { save(); setDraft(null); setActive(false); }}
      maxLength={NOTE_LIMIT}
      multiline
      style={{ minHeight: active || (draft ?? saved) ? 72 : COMPACT, textAlignVertical: "top", backgroundColor: colors.surface, color: colors.text, borderRadius: RADIUS, paddingHorizontal: 14, paddingVertical: 10, fontSize: 15, lineHeight: 21 }}
    />
  );
}

function Rating({ value, onChange }: { value: number | null; onChange: (value: number | null) => void }) {
  const colors = useTheme();
  return (
    <View style={{ flexDirection: "row", borderRadius: RADIUS, overflow: "hidden", backgroundColor: colors.surface }}>
      <View style={{ width: 34, alignItems: "flex-end", justifyContent: "center", backgroundColor: value === null ? "transparent" : colors.accentSurface }}>
        <Icon name="star" size={18} color={value === null ? colors.textMuted : colors.accent} filled={value !== null} />
      </View>
      {Array.from({ length: 10 }, (_, at) => at + 1).map((number) => {
        const on = value !== null && number <= value;
        return (
          <Pressable
            key={number}
            accessibilityRole="button"
            accessibilityLabel={`${t("server.field_rating")} ${number} / 10`}
            accessibilityState={{ selected: value === number }}
            testID={`rate-${number}`}
            onPress={() => onChange(value === number ? null : number)}
            style={{ flex: 1, height: COMPACT, alignItems: "center", justifyContent: "center", backgroundColor: on ? colors.accentSurface : "transparent" }}
          >
            <Text size="strong" tone={on ? "accent" : "muted"} style={value === number ? { fontSize: 19 } : null}>{number}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const EpisodeRow = memo(function EpisodeRow({ item, favorite, minutes, future, onMark, onFavorite }: {
  item: Known; favorite: boolean; minutes: number | null; future: boolean; onMark: (item: Known) => void; onFavorite: (item: Known, on: boolean) => void;
}) {
  const colors = useTheme();
  const name = item.name || `${item.episode}`;
  return (
    <View style={{ flexDirection: "row", alignItems: "center", paddingLeft: SPACE, paddingRight: 8, opacity: future && !item.watched ? 0.6 : 1 }}>
      <Pressable
        accessibilityRole="checkbox"
        aria-checked={item.watched}
        accessibilityLabel={`${t("upcoming.episode_line", { season: item.season, episode: item.episode })}, ${name}`}
        testID={`episode-${item.season}-${item.episode}`}
        onPress={() => onMark(item)}
        style={({ pressed }) => ({ flex: 1, minHeight: 58, flexDirection: "row", alignItems: "center", gap: 14, opacity: pressed ? 0.6 : 1 })}
      >
        <Ring on={item.watched} />
        <View style={{ flex: 1 }}>
          <Text size="strong" numberOfLines={2}>{item.episode}. {name}</Text>
          <Text size="small" tone="muted">{[future ? `${t("episode.not_aired")} · ${dayText(item.air)}` : dayText(item.air), minutes ? minutesText(minutes) : ""].filter(Boolean).join(" · ")}</Text>
        </View>
      </Pressable>
      <IconButton icon="heart" label={t(favorite ? "episode.favorite_remove" : "episode.favorite_add")} selected={favorite} filled={favorite} color={favorite ? colors.danger : colors.textMuted} onPress={() => onFavorite(item, !favorite)} />
    </View>
  );
});

/** One of the small actions that share a line: an icon above its name. */
function Action({ icon, label, onPress, on, testID }: { icon: IconName; label: string; onPress: () => void; on?: boolean; testID?: string }) {
  const colors = useTheme();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={on === undefined ? {} : { selected: on }}
      testID={testID}
      onPress={onPress}
      style={({ pressed }) => ({ flex: 1, minHeight: TOUCH, alignItems: "center", gap: 2, paddingHorizontal: 2, paddingTop: 5, opacity: pressed ? 0.65 : 1 })}
    >
      <Icon name={icon} size={20} color={on ? colors.accent : colors.textSoft} filled={on ?? false} />
      <Text numberOfLines={2} tone={on ? "accent" : "soft"} style={{ fontSize: 12, lineHeight: 15, fontWeight: "600", textAlign: "center" }}>{label}</Text>
    </Pressable>
  );
}

function ListPicker({ media, open, onClose }: { media: string; open: boolean; onClose: () => void }) {
  const session = useSession();
  const colors = useTheme();
  const [name, setName] = useState("");
  const [wrong, setWrong] = useState(false);
  const add = () => {
    let ok = true;
    session.edit((tx) => {
      try {
        setInList(tx, createList(tx, name), media, true);
      } catch (error) {
        if (!(error instanceof NameError)) throw error;
        ok = false;
      }
    });
    setWrong(!ok);
    if (ok) setName("");
  };
  return (
    <Sheet open={open} title={t("detail.add_list")} onClose={onClose}>
      {open ? allLists(session.store).map(({ id, list }) => {
        const inside = list.items.some((item) => item.media === media);
        return (
          <Row key={id} title={list.name} tone={inside ? "accent" : "text"} right={inside ? <Icon name="check" color={colors.accent} /> : <Icon name="plus" color={colors.textMuted} />} onPress={() => session.edit((tx) => setInList(tx, id, media, !inside))} />
        );
      }) : null}
      <View style={{ paddingHorizontal: SPACE, paddingTop: 10, gap: 10 }}>
        <Field label={t("phone.new_list")} placeholder={t("lists.name_ph")} value={name} onChangeText={(text) => { setName(text); setWrong(false); }} onSubmitEditing={() => { if (name.trim()) add(); }} />
        {wrong ? <Text size="small" tone="danger">{t("phone.name_taken")}</Text> : null}
        <Button label={t("common.add")} disabled={!name.trim()} onPress={add} />
      </View>
    </Sheet>
  );
}

type Line = { type: "season"; season: SeasonMeta | { number: number; count: number; name: string }; items: Known[] } | { type: "all"; season: number; watched: boolean } | { type: "episode"; item: Known };

/** `all`: every episode that is out has been watched. */
function seasonState(items: Known[], today: string) {
  const out = items.filter((item) => item.watched || (item.air !== null && item.air <= today)).length;
  const seen = items.filter((item) => item.watched).length;
  return { out, seen, all: out > 0 && seen >= out };
}

export function TitleScreen({ route }: { route: RouteProp<Screens, "Title"> }) {
  const { kind, id } = route.params;
  const media = mediaOf(kind, id);
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const { store } = session;
  const [failed, setFailed] = useState(false);
  const [lists, setLists] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [opened, setOpened] = useState<number | null>(null);
  const [marking, setMarking] = useState<string | null>(null);

  const title = titleOf(store, media);
  const meta = metaOf(store, media);
  const detail = store.get<Detail & Obj>("detail", media);
  const name = nameOf(store, media);
  const today = localDay();
  const version = store.version;
  const own = useMemo(() => (kind === "tv" ? episodesByShow(store).get(id) ?? new Map() : new Map()), [store, version, kind, id]);
  const known = useMemo(() => (kind === "tv" ? knownEpisodes(meta, own) : []), [kind, meta, own]);
  const progress = kind === "tv" ? progressOf(meta, own, today) : null;

  const finished = progress !== null && progress.aired > 0 && progress.watched >= progress.aired;

  useEffect(() => {
    if (!session.status.ready) return;
    let here = true;
    setFailed(false);
    session.refresh(media).catch(() => { if (here) setFailed(true); });
    return () => { here = false; };
  }, [session, media, session.status.ready, session.status.token]);
  useEffect(() => nav.setOptions({ title: name } as object), [nav, name]);

  const minutes = useMemo(() => {
    const found = new Map<string, number | null>();
    for (const season of meta?.seasons ?? []) for (const [number, , , long] of season.episodes) found.set(`${season.number}:${number}`, long);
    return found;
  }, [meta]);
  const lines = useMemo(() => {
    const bySeason = new Map<number, Known[]>();
    for (const item of known) bySeason.set(item.season, [...(bySeason.get(item.season) ?? []), item]);
    const seasons = new Map((meta?.seasons ?? []).map((season) => [season.number, season as Extract<Line, { type: "season" }>["season"]]));
    for (const number of bySeason.keys()) if (!seasons.has(number)) seasons.set(number, { number, count: 0, name: "" });
    // Specials are listed last.
    const order = [...seasons.keys()].sort((a, b) => (a || Infinity) - (b || Infinity));
    return order.flatMap((number): Line[] => {
      const season = seasons.get(number);
      const items = bySeason.get(number) ?? [];
      if (!season) return [];
      if (opened !== number || !items.length) return [{ type: "season", season, items }];
      return [{ type: "season", season, items }, { type: "all", season: number, watched: seasonState(items, today).all }, ...items.map((item): Line => ({ type: "episode", item }))];
    });
  }, [known, meta, opened, today]);

  const mark = useCallback((item: Known) => void session.edit((tx) => setEpisode(tx, id, item.season, item.episode, !item.watched)), [session, id]);
  const favorite = useCallback((item: Known, on: boolean) => void session.edit((tx) => setEpisodeFavorite(tx, id, item.season, item.episode, on)), [session, id]);
  const markMany = async (season: number | null, watched: boolean) => {
    setMarking(String(season));
    await session.markSeason(id, season, watched);
    setMarking(null);
  };

  const row = ({ item: line }: { item: Line }) => {
    if (line.type === "episode") {
      const { item } = line;
      const key = `${item.season}:${item.episode}`;
      return <EpisodeRow item={item} favorite={own.get(key)?.favorite ?? false} minutes={minutes.get(key) ?? null} future={!item.air || item.air > today} onMark={mark} onFavorite={favorite} />;
    }
    if (line.type === "all") {
      return <Button label={t(line.watched ? "episode.season_unwatched" : "episode.season_watched")} icon={line.watched ? "undo" : "check"} busy={marking === String(line.season)} disabled={marking !== null} testID={`season-all-${line.season}`} onPress={() => void markMany(line.season, !line.watched)} style={{ minHeight: COMPACT, marginHorizontal: SPACE, marginTop: 8 }} />;
    }
    const { season, items } = line;
    const { out, seen, all } = seasonState(items, today);
    const count = t("phone.progress", { watched: seen, aired: out });
    const open = opened === season.number;
    const label = season.name || `${t("common.season")} ${season.number}`;
    return (
      <View style={{ marginHorizontal: SPACE, marginTop: 6, backgroundColor: colors.surface, borderRadius: RADIUS, flexDirection: "row", alignItems: "center" }}>
        <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} testID={`season-${season.number}`} onPress={() => setOpened(open ? null : season.number)} style={({ pressed }) => ({ flex: 1, minHeight: 54, flexDirection: "row", alignItems: "center", gap: 12, paddingLeft: 14, opacity: pressed ? 0.65 : 1 })}>
          <Icon name={open ? "up" : "down"} color={colors.textSoft} size={20} />
          <View style={{ flex: 1, gap: 1, paddingVertical: 7 }}>
            <Text size="strong" numberOfLines={1}>{label}</Text>
            <Text size="small" tone={all ? "accent" : "muted"}>{items.length ? (all ? `${t("status.watched")} · ${count}` : count) : failed ? t("detail.no_episodes") : t("phone.episodes_loading")}</Text>
          </View>
        </Pressable>
        <Pressable
          accessibilityRole="checkbox"
          aria-checked={all}
          accessibilityLabel={`${label}: ${t(all ? "episode.season_unwatched" : "episode.season_watched")}`}
          disabled={marking !== null}
          testID={`season-mark-${season.number}`}
          onPress={() => void markMany(season.number, !all)}
          style={({ pressed }) => ({ width: 56, minHeight: 54, alignItems: "center", justifyContent: "center", opacity: marking !== null ? 0.4 : pressed ? 0.6 : 1 })}
        >
          <Ring on={all} />
        </Pressable>
      </View>
    );
  };

  const section = (text: string) => <Text size="title" accessibilityRole="header" style={{ paddingHorizontal: SPACE, paddingTop: 10 }}>{text}</Text>;
  const backdrop = imageUrl(meta?.backdrop, "w780");
  const facts = [
    meta?.date?.slice(0, 4) ?? "", kind === "movie" && meta?.runtime ? minutesText(meta.runtime) : "",
    meta?.vote ? `TMDb ${meta.vote.toFixed(1)}` : "",
  ].filter(Boolean).join(" · ");
  const openPerson = (person: Person) => (nav as unknown as { push(screen: "Person", params: Screens["Person"]): void }).push("Person", { id: person.id, name: person.name, role: "actor", kind });
  const openSimilar = (card: MediaCard) => {
    store.write((tx) => putCard(tx, card));
    (nav as unknown as { push(screen: "Title", params: Screens["Title"]): void }).push("Title", { kind: card.kind, id: card.id });
  };

  // A show's episodes come first; its story waits below them.
  const about = detail ? (
    <>
      {detail.overview ? <Text style={{ paddingHorizontal: SPACE }}>{detail.overview}</Text> : null}
      {detail.trailer ? <Button label={t("detail.watch_trailer")} icon="play" onPress={() => void Linking.openURL(detail.trailer ?? "").catch(() => undefined)} style={{ marginHorizontal: SPACE }} /> : null}
    </>
  ) : null;

  const header = (
    <View style={{ gap: 10 }}>
      <View style={{ marginBottom: 4 }}>
        {backdrop ? <Image source={backdrop} cachePolicy="disk" contentFit="cover" accessible={false} style={{ width: "100%", aspectRatio: 2.1, maxHeight: 340, opacity: colors.dark ? 0.75 : 1 }} /> : null}
        <View style={{ flexDirection: "row", gap: 16, paddingHorizontal: SPACE, marginTop: backdrop ? -44 : 8 }}>
          <Poster path={meta?.poster} name={name} width={116} />
          <View style={{ flex: 1, gap: 4, paddingTop: backdrop ? 54 : 8 }}>
            <Text size="title" testID="title">{name}</Text>
            {meta?.localTitle && meta.localTitle !== name ? <Text tone="soft">{meta.localTitle}</Text> : null}
            <Text size="small" tone="muted">{facts}</Text>
            <Text size="small" tone="muted">{meta?.genres.map(([, genre]) => genre).join(", ")}</Text>
          </View>
        </View>
      </View>
      <View style={{ flexDirection: "row", gap: 8, paddingHorizontal: SPACE }}>
        {STATUSES.map((status) => (
          <Button key={status} label={t(`status.${status.toLowerCase()}`)} testID={`status-${status}`} selected={title.status === status} onPress={() => { if (title.status !== status) session.edit((tx) => setStatus(tx, media, status)); }} small={width < 380} style={{ flex: 1, minHeight: COMPACT, paddingVertical: 6, paddingHorizontal: width < 380 ? 3 : 6 }} />
        ))}
      </View>
      <View style={{ flexDirection: "row", paddingHorizontal: SPACE }}>
        <Action label={t("phone.favorites")} icon="heart" testID="favorite" on={title.favorite} onPress={() => session.edit((tx) => setFavorite(tx, media, !title.favorite))} />
        <Action label={t("nav.lists")} icon="list" onPress={() => setLists(true)} />
        {title.status === "WATCHED" ? (
          <Action label={`${t("phone.rewatch")}${title.rewatch_count ? ` · ${title.rewatch_count}` : ""}`} icon="plus" onPress={() => session.edit((tx) => setStatus(tx, media, "WATCHED", true))} />
        ) : null}
        {title.status ? <Action label={t("lists.remove")} icon="trash" testID="remove" onPress={() => setRemoving(true)} /> : null}
      </View>
      <View style={{ paddingHorizontal: SPACE, gap: 8 }}>
        <Rating value={title.rating} onChange={(value) => session.edit((tx) => setRating(tx, media, value))} />
        <Note key={media} media={media} />
      </View>
      {failed && !meta?.full ? <Text size="small" tone="warning" style={{ paddingHorizontal: SPACE }}>{t("phone.details_failed")}</Text> : null}
      {kind === "movie" ? about : null}
      {progress && lines.length ? (
        <View style={{ gap: 6 }}>
          {section(t("detail.seasons"))}
          <View style={{ paddingHorizontal: SPACE, flexDirection: "row", alignItems: "center", gap: 14 }}>
            <View style={{ flex: 1, gap: 6 }}>
              <Text size="small" tone="soft" testID="progress">{t("phone.progress", { watched: progress.watched, aired: progress.aired })}</Text>
              <Progress value={progress.watched} total={progress.aired} />
            </View>
            <Button small label={t(finished ? "episode.show_unwatched" : "episode.show_watched")} icon={finished ? "undo" : "check"} busy={marking === "null"} disabled={marking !== null} testID="mark-show" onPress={() => void markMany(null, !finished)} style={{ minHeight: COMPACT, maxWidth: "58%", paddingVertical: 6, paddingHorizontal: 14 }} />
          </View>
        </View>
      ) : null}
    </View>
  );

  const footer = detail ? (
    <View style={{ gap: 12, paddingTop: 20 }}>
      {kind === "tv" ? about : null}
      {detail.providers.names.length ? (
        <>
          {section(t("provider.title"))}
          <Text style={{ paddingHorizontal: SPACE }}>{detail.providers.names.join(", ")}</Text>
          <Text size="small" tone="muted" style={{ paddingHorizontal: SPACE }}>{t("provider.attribution")}</Text>
          {detail.providers.link ? <Button label={t("provider.tmdb_link")} kind="quiet" onPress={() => void Linking.openURL(detail.providers.link ?? "").catch(() => undefined)} style={{ alignSelf: "flex-start" }} /> : null}
        </>
      ) : null}
      {detail.makers.length ? (
        <>
          {section(t(kind === "tv" ? "detail.creators" : "detail.director"))}
          <Text style={{ paddingHorizontal: SPACE }}>{detail.makers.join(", ")}</Text>
        </>
      ) : null}
      {detail.cast.length ? (
        <>
          {section(t("detail.cast"))}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 12, paddingHorizontal: SPACE }}>
            {detail.cast.map((person, at) => (
              <Pressable key={`${person.id}:${at}`} accessibilityRole="button" accessibilityLabel={`${person.name}, ${person.role}`} testID={`cast-${person.id}`} onPress={() => openPerson(person)} style={({ pressed }) => ({ width: 92, gap: 4, opacity: pressed ? 0.7 : 1 })}>
                <Poster path={person.photo} name={person.name} width={92} size="w185" />
                <Text size="small" numberOfLines={2} style={{ fontWeight: "600" }}>{person.name}</Text>
                <Text size="small" tone="muted" numberOfLines={2}>{person.role}</Text>
              </Pressable>
            ))}
          </ScrollView>
        </>
      ) : null}
      {detail.similar.length ? (
        <>
          {section(t(kind === "tv" ? "detail.similar_shows" : "detail.similar_movies"))}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 12, paddingHorizontal: SPACE }}>
            {detail.similar.map((card) => (
              <Pressable key={card.id} accessibilityRole="button" accessibilityLabel={card.title} onPress={() => openSimilar(card)} style={({ pressed }) => ({ width: 108, gap: 5, opacity: pressed ? 0.7 : 1 })}>
                <Poster path={card.poster} name={card.title} width={108} size="w185" />
                <Text size="small" numberOfLines={2} style={{ fontWeight: "600" }}>{card.title}</Text>
              </Pressable>
            ))}
          </ScrollView>
        </>
      ) : null}
      <Text size="small" tone="muted" style={{ paddingHorizontal: SPACE }}>{t(kind === "tv" ? "detail.tv_attribution" : "detail.movie_attribution")}</Text>
    </View>
  ) : null;

  return (
    <View style={{ flex: 1, backgroundColor: colors.background }}>
      <FlatList
        testID="title-page"
        data={kind === "tv" ? lines : []}
        keyExtractor={(line) => (line.type === "season" ? `s${line.season.number}` : line.type === "all" ? `a${line.season}` : `e${line.item.season}:${line.item.episode}`)}
        renderItem={row}
        ListHeaderComponent={header}
        ListFooterComponent={footer}
        automaticallyAdjustKeyboardInsets
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ paddingBottom: insets.bottom + 32 }}
      />
      <ListPicker media={media} open={lists} onClose={() => setLists(false)} />
      <Confirm open={removing} title={t("phone.remove_confirm")} detail={t("phone.remove_help")} action={t("lists.remove")} danger onClose={() => setRemoving(false)} onAccept={() => session.edit((tx) => setStatus(tx, media, null))} />
    </View>
  );
}
