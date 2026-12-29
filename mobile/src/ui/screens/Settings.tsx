import { View } from "react-native";

import { useSession } from "../context.tsx";
import { LANGUAGES, languageName, t } from "../i18n.ts";
import { Icon } from "../icons.tsx";
import { useNav } from "../nav.ts";
import { Group, Page, Row, Text } from "../parts.tsx";
import { useTheme } from "../theme.ts";

export function SettingsScreen() {
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const { language } = session.settings;
  const mark = (on: boolean) => (on ? <Icon name="check" color={colors.accent} /> : <View />);
  return (
    <Page>
      <Group>
        <Row title={t("appearance.title")} testID="settings-look" onPress={() => nav.navigate("Look")} />
      </Group>
      <Text size="title" accessibilityRole="header">{t("settings.language")}</Text>
      <Group>
        {["", ...LANGUAGES].map((code) => <Row key={code} testID={`language-${code || "system"}`} title={code ? languageName(code) : t("phone.system")} tone={code === language ? "accent" : "text"} right={mark(code === language)} onPress={() => { session.setSettings({ language: code }); void session.fill(); }} />)}
      </Group>
    </Page>
  );
}
