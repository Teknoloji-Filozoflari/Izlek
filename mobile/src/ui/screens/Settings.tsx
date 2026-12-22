import type { Theme } from "../../app/session.ts";
import { View } from "react-native";

import { useSession } from "../context.tsx";
import { LANGUAGES, languageName, t } from "../i18n.ts";
import { Icon } from "../icons.tsx";
import { Group, Page, Row, Text } from "../parts.tsx";
import { useTheme } from "../theme.ts";

const THEMES: Theme[] = ["system", "dark", "light"];

export function SettingsScreen() {
  const session = useSession();
  const colors = useTheme();
  const { theme, language } = session.settings;
  const mark = (on: boolean) => (on ? <Icon name="check" color={colors.accent} /> : <View />);
  return (
    <Page>
      <Text size="title" accessibilityRole="header">{t("phone.theme")}</Text>
      <Group>
        {THEMES.map((value) => <Row key={value} title={t(value === "system" ? "phone.system" : `phone.theme_${value}`)} tone={value === theme ? "accent" : "text"} right={mark(value === theme)} onPress={() => session.setSettings({ theme: value })} />)}
      </Group>
      <Text size="title" accessibilityRole="header">{t("settings.language")}</Text>
      <Group>
        {["", ...LANGUAGES].map((code) => <Row key={code} testID={`language-${code || "system"}`} title={code ? languageName(code) : t("phone.system")} tone={code === language ? "accent" : "text"} right={mark(code === language)} onPress={() => { session.setSettings({ language: code }); void session.fill(); }} />)}
      </Group>
    </Page>
  );
}
