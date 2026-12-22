import { View } from "react-native";

import { resolveConflict, type OpenConflict } from "../../core/engine.ts";
import { nameOf } from "../../core/library.ts";
import { useSession } from "../context.tsx";
import { t } from "../i18n.ts";
import { Button, Card, Page, Text } from "../parts.tsx";

const valueText = (field: OpenConflict["field"], value: OpenConflict["local"]): string =>
  value === null || value === "" ? t("server.empty") : field === "rating" ? `${value} / 10` : String(value);

export function ConflictsScreen() {
  const session = useSession();
  const conflicts = session.conflicts();
  return (
    <Page>
      <Text tone="soft">{t(conflicts.length ? "server.conflicts_help" : "server.conflicts_done")}</Text>
      {conflicts.map((conflict) => (
        <Card key={`${conflict.key}|${conflict.field}`}>
          <Text size="strong">{nameOf(session.store, conflict.media)} · {t(`server.field_${conflict.field}`)}</Text>
          {(["local", "server"] as const).map((side) => (
            <View key={side} style={{ gap: 8 }}>
              <Text size="small" tone="muted">{t(side === "local" ? "server.on_this_device" : "server.on_server")}</Text>
              <Text>{valueText(conflict.field, conflict[side])}</Text>
              <Button label={t(side === "local" ? "server.keep_local" : "server.keep_server")} onPress={() => session.edit((tx) => resolveConflict(tx, conflict, side))} />
            </View>
          ))}
        </Card>
      ))}
    </Page>
  );
}
