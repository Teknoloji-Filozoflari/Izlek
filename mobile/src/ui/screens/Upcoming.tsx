import { useMemo } from "react";
import { Pressable, SectionList, Switch, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { nameOf } from "../../core/library.ts";
import { metaOf } from "../../core/meta.ts";
import { upcoming, type UpcomingEpisode } from "../../core/shows.ts";
import { useSession } from "../context.tsx";
import { dayText, t } from "../i18n.ts";
import { useNav } from "../nav.ts";
import { Chips, Empty, Poster, Screen, Text } from "../parts.tsx";
import { SPACE, useTheme } from "../theme.ts";

function heading(item: UpcomingEpisode): string {
  if (item.days === 0) return t("upcoming.today");
  if (item.days === 1) return t("upcoming.tomorrow");
  const weekday = (new Date(`${item.air}T00:00:00Z`).getUTCDay() + 6) % 7;
  return `${dayText(item.air)}, ${t(`upcoming.weekday.${weekday}`)}`;
}

export function UpcomingScreen() {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const insets = useSafeAreaInsets();
  const { store, settings } = session;
  const { days, includePlanned } = settings;
  const version = store.version;
  const { sections, announced } = useMemo(() => {
    const schedule = upcoming(store, { days, includePlanned });
    const groups: { title: string; key: string; data: UpcomingEpisode[] }[] = [];
    for (const item of schedule.episodes) {
      const last = groups.at(-1);
      if (last?.key === item.air) last.data.push(item);
      else groups.push({ title: heading(item), key: item.air, data: [item] });
    }
    return { sections: groups, announced: schedule.announced };
  }, [store, version, days, includePlanned]);

  const row = ({ item }: { item: UpcomingEpisode }) => {
    const name = nameOf(store, `tv:${item.id}`);
    const badge = item.premiere ? t("upcoming.badge.premiere", { season: item.season })
      : item.finale ? t("upcoming.badge.finale")
        : item.behind ? t("upcoming.badge.behind", { count: item.behind })
          : !item.started ? t("upcoming.badge.not_started") : null;
    return (
      <Pressable accessibilityRole="button" onPress={() => nav.navigate("Title", { kind: "tv", id: item.id })} style={({ pressed }) => ({ flexDirection: "row", gap: 14, paddingHorizontal: SPACE, paddingVertical: 8, opacity: pressed ? 0.7 : 1 })}>
        <Poster path={metaOf(store, `tv:${item.id}`)?.poster} name={name} width={56} size="w185" />
        <View style={{ flex: 1, justifyContent: "center", gap: 2 }}>
          <Text size="strong" numberOfLines={1}>{name}</Text>
          <Text size="small" tone="soft" numberOfLines={1}>{t("upcoming.episode_line", { season: item.season, episode: item.episode })}{item.name ? ` · ${item.name}` : ""}</Text>
          {badge ? <Text size="small" tone={item.behind && !item.premiere && !item.finale ? "warning" : "accent"}>{badge}</Text> : null}
        </View>
        {item.days > 1 ? <Text size="small" tone="muted" style={{ alignSelf: "center" }}>{t("upcoming.in_days", { count: item.days })}</Text> : null}
      </Pressable>
    );
  };

  return (
    <Screen>
      <SectionList
        testID="upcoming"
        sections={sections}
        keyExtractor={(item) => `${item.id}:${item.season}:${item.episode}`}
        renderItem={row}
        stickySectionHeadersEnabled={false}
        renderSectionHeader={({ section }) => <Text size="title" accessibilityRole="header" style={{ paddingHorizontal: SPACE, paddingTop: 18, paddingBottom: 4 }}>{section.title}</Text>}
        contentContainerStyle={{ paddingTop: insets.top + 8, paddingBottom: 24 }}
        ListHeaderComponent={
          <View style={{ gap: 14 }}>
            <Text size="hero" accessibilityRole="header" style={{ paddingHorizontal: SPACE, minHeight: 48, textAlignVertical: "center", paddingTop: 7 }}>{t("nav.upcoming")}</Text>
            <Chips value={String(days)} onChange={(value) => session.setSettings({ days: Number(value) })} items={[7, 30, 90].map((count) => ({ value: String(count), label: t("upcoming.range", { days: count }) }))} />
            <View style={{ flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: SPACE }}>
              <Text size="small" tone="soft" style={{ flex: 1 }}>{t("upcoming.include_planned")}</Text>
              <Switch accessibilityLabel={t("upcoming.include_planned")} value={includePlanned} onValueChange={(value) => session.setSettings({ includePlanned: value })} trackColor={{ true: colors.accent, false: colors.border }} thumbColor={colors.text} />
            </View>
          </View>
        }
        ListEmptyComponent={<Empty title={t("upcoming.empty_title")} detail={t("upcoming.empty_detail")} />}
        ListFooterComponent={
          <View style={{ paddingTop: 20, gap: 6 }}>
            {announced.length ? <Text size="title" accessibilityRole="header" style={{ paddingHorizontal: SPACE }}>{t("upcoming.announced_title")}</Text> : null}
            {announced.map((item) => (
              <Pressable key={item.id} accessibilityRole="button" onPress={() => nav.navigate("Title", { kind: "tv", id: item.id })} style={{ paddingHorizontal: SPACE, paddingVertical: 9, minHeight: 48 }}>
                <Text size="strong">{nameOf(store, `tv:${item.id}`)}</Text>
                <Text size="small" tone="muted">{item.season ? t("upcoming.season_coming", { season: item.season }) : t("upcoming.more_coming")}</Text>
              </Pressable>
            ))}
            <Text size="small" tone="muted" style={{ padding: SPACE }}>{t("upcoming.note")}</Text>
          </View>
        }
      />
    </Screen>
  );
}
