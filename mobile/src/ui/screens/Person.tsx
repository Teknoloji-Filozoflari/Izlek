import type { RouteProp } from "@react-navigation/native";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ActivityIndicator, FlatList, Switch, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { isSaved } from "../../core/library.ts";
import type { Card } from "../../core/meta.ts";
import type { MediaKind } from "../../core/records.ts";
import type { TmdbCode } from "../../core/tmdb.ts";
import { useSession } from "../context.tsx";
import { t } from "../i18n.ts";
import type { Screens } from "../nav.ts";
import { Button, Chips, Empty, Text } from "../parts.tsx";
import { SPACE, useTheme } from "../theme.ts";
import { Result } from "./Result.tsx";
import { TokenCard } from "./Token.tsx";

/** What an actor played in or a director made. */
export function PersonScreen({ route }: { route: RouteProp<Screens, "Person"> }) {
  const { id, role } = route.params;
  const session = useSession();
  const colors = useTheme();
  const insets = useSafeAreaInsets();
  const [kind, setKind] = useState<MediaKind>(route.params.kind);
  const [hide, setHide] = useState(false);
  const [cards, setCards] = useState<{ [kind in MediaKind]?: Card[] }>({});
  const [problem, setProblem] = useState<TmdbCode | null>(null);
  const { store } = session;
  const { token } = session.status;

  const load = useCallback(async (wanted: MediaKind) => {
    setProblem(null);
    const found = await session.works(id, wanted, role);
    if (typeof found === "string") setProblem(found);
    else setCards((before) => ({ ...before, [wanted]: found }));
  }, [session, id, role]);
  const known = cards[kind];
  useEffect(() => {
    if (token === "ok" && !known) void load(kind);
  }, [load, kind, known, token]);
  const shown = useMemo(() => (hide ? known?.filter((card) => !isSaved(store, `${card.kind}:${card.id}`)) : known), [known, hide, store, store.version]);

  return (
    <View style={{ flex: 1, backgroundColor: colors.background }}>
      <FlatList
        testID="person-page"
        data={shown ?? []}
        keyExtractor={(card) => `${card.kind}:${card.id}`}
        renderItem={({ item }) => <Result card={item} />}
        ListHeaderComponent={
          <View style={{ gap: 6, paddingBottom: 6 }}>
            <Chips<MediaKind> value={kind} onChange={setKind} items={[{ value: "movie", label: t("common.movies") }, { value: "tv", label: t("common.shows") }]} />
            <View style={{ flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: SPACE, minHeight: 44 }}>
              <Text size="small" tone="soft" style={{ flex: 1 }}>{t("phone.hide_saved")}</Text>
              <Switch testID="hide-saved" accessibilityLabel={t("phone.hide_saved")} value={hide} onValueChange={setHide} trackColor={{ true: colors.accent, false: colors.border }} thumbColor={colors.text} />
            </View>
            {session.status.ready && token !== "ok" ? <View style={{ paddingHorizontal: SPACE }}><TokenCard /></View> : null}
          </View>
        }
        ListEmptyComponent={
          token !== "ok" ? null : problem ? (
            <Empty title={t("search.failed")} detail={t(problem === "network" ? "errors.network" : "errors.generic_detail")}>
              <Button label={t("common.retry")} onPress={() => void load(kind)} />
            </Empty>
          ) : shown ? <Empty title={t("search.no_results")} /> : <ActivityIndicator color={colors.accent} style={{ padding: 24 }} />
        }
        contentContainerStyle={{ paddingTop: 4, paddingBottom: insets.bottom + 24 }}
      />
    </View>
  );
}
