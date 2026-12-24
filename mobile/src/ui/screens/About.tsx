import { Linking } from "react-native";
import { SvgXml } from "react-native-svg";

import { TMDB_LOGO } from "../tmdbLogo.ts";
import { useSession } from "../context.tsx";
import { t } from "../i18n.ts";
import { Button, Card, Page, Text } from "../parts.tsx";

const PRIVACY = "https://github.com/Teknoloji-Filozoflari/Izlek/blob/main/docs/privacy.md";

const open = (url: string) => () => void Linking.openURL(url).catch(() => undefined);

export function AboutScreen() {
  const session = useSession();
  return (
    <Page>
      <Card>
        <Text size="title">{t("settings.about_version", { version: session.version })}</Text>
        <Text tone="soft">{t("phone.tag_note")}</Text>
        <Button label={t("phone.source")} onPress={open("https://github.com/Teknoloji-Filozoflari/Izlek")} />
        <Button label={t("phone.privacy")} testID="privacy" onPress={open(PRIVACY)} />
      </Card>
      <Card>
        <SvgXml xml={TMDB_LOGO} width={190} height={25} accessibilityLabel="TMDB" />
        <Text size="small" tone="soft">{t("settings.tmdb_notice")}</Text>
        <Text size="small" tone="soft">{t("settings.tmdb_data")}</Text>
        <Text size="small" tone="soft">{t("settings.justwatch")}</Text>
        <Button label="TMDB" onPress={open("https://www.themoviedb.org")} />
      </Card>
    </Page>
  );
}
