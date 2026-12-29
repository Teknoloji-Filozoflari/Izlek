import { useSafeAreaInsets } from "react-native-safe-area-context";
import { ScrollView } from "react-native";

import { allLists } from "../../core/library.ts";
import { useSession } from "../context.tsx";
import { momentText, t } from "../i18n.ts";
import { useNav } from "../nav.ts";
import { Group, Row, Screen, Text } from "../parts.tsx";
import { SPACE, useTheme } from "../theme.ts";

export function MoreScreen() {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const insets = useSafeAreaInsets();
  const { server, token } = session.status;
  const attention = server.needsPassword || server.deletion || session.conflicts().length > 0;
  const serverText = server.address === null ? t("token.disconnected")
    : attention ? t("server.attention")
      : server.problem ? t("server.offline") : t("server.last_sync", { when: momentText(session.lastSync()) });
  const tokenText = token === "ok" ? t("server.connected") : t(token === "refused" ? "phone.token_refused" : "token.disconnected");
  return (
    <Screen>
      <ScrollView contentContainerStyle={{ padding: SPACE, paddingTop: insets.top + 14, gap: SPACE, width: "100%", maxWidth: 640, alignSelf: "center" }}>
        <Text size="hero" accessibilityRole="header">{t("phone.more")}</Text>
        <Group>
          <Row icon="list" title={t("nav.lists")} detail={t("backup.lists", { count: allLists(session.store).length })} testID="more-lists" onPress={() => nav.navigate("Lists")} />
          <Row icon="trophy" title={t("page.awards")} testID="more-awards" onPress={() => nav.navigate("Awards")} />
        </Group>
        <Group>
          <Row icon="server" title={t("server.title")} detail={serverText} testID="more-server" onPress={() => nav.navigate("Server")} />
          <Row icon="key" title="TMDb" detail={tokenText} testID="more-token" onPress={() => nav.navigate("Token")} />
          <Row icon="file" title={t("settings.data")} testID="more-backup" onPress={() => nav.navigate("Backup")} />
        </Group>
        <Group>
          <Row icon="gear" title={t("settings.title")} testID="more-settings" onPress={() => nav.navigate("Settings")} />
          <Row icon="info" title={t("settings.about")} testID="more-about" onPress={() => nav.navigate("About")} />
        </Group>
      </ScrollView>
    </Screen>
  );
}
