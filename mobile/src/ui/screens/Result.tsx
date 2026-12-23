import { Pressable, View } from "react-native";

import { putCard } from "../../core/fill.ts";
import type { Card } from "../../core/meta.ts";
import { titleOf } from "../../core/records.ts";
import { useSession } from "../context.tsx";
import { Icon } from "../icons.tsx";
import { t } from "../i18n.ts";
import { useNav } from "../nav.ts";
import { IconButton, Poster, Text } from "../parts.tsx";
import { SPACE, TOUCH, useTheme } from "../theme.ts";

/** A title found on TMDb: open it, or add it at once. */
export function Result({ card }: { card: Card }) {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const { status } = titleOf(session.store, `${card.kind}:${card.id}`);
  const open = () => {
    session.store.write((tx) => putCard(tx, card));
    nav.navigate("Title", { kind: card.kind, id: card.id });
  };
  return (
    <View style={{ flexDirection: "row", alignItems: "center", paddingRight: 8 }}>
      <Pressable accessibilityRole="button" testID={`result-${card.id}`} onPress={open} style={({ pressed }) => ({ flex: 1, flexDirection: "row", gap: 14, paddingLeft: SPACE, paddingVertical: 8, opacity: pressed ? 0.7 : 1 })}>
        <Poster path={card.poster} name={card.title} width={56} size="w185" />
        <View style={{ flex: 1, justifyContent: "center", gap: 2 }}>
          <Text size="strong" numberOfLines={2}>{card.title}</Text>
          {card.localTitle ? <Text size="small" tone="soft" numberOfLines={1}>{card.localTitle}</Text> : null}
          <Text size="small" tone="muted">{[card.year, card.vote ? `TMDb ${card.vote.toFixed(1)}` : ""].filter(Boolean).join(" · ")}</Text>
          {status ? <Text size="small" tone="accent">{t(`status.${status.toLowerCase()}`)}</Text> : null}
        </View>
      </Pressable>
      {status ? <View style={{ width: TOUCH, alignItems: "center" }}><Icon name="check" color={colors.accent} /></View> : (
        <IconButton icon="plus" color={colors.accent} testID={`add-${card.id}`} label={`${card.title}: ${t("detail.add_library")}`} onPress={() => session.add(card, "PLANNED")} />
      )}
    </View>
  );
}
