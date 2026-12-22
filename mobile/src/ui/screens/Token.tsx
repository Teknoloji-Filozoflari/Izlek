import { useState } from "react";
import { Linking, View } from "react-native";

import { clipboardText } from "../../app/device";
import { useSession } from "../context.tsx";
import { t } from "../i18n.ts";
import { useNav } from "../nav.ts";
import { Button, Card, Field, Page, Text } from "../parts.tsx";

const TOKEN_PAGE = "https://www.themoviedb.org/settings/api";

const PROBLEMS: { [code: string]: string } = {
  token: "phone.token_wrong", network: "errors.network", keystore: "phone.keystore_failed",
};

/** Shown while there is no working token; the library stays usable. */
export function TokenCard() {
  const session = useSession();
  const nav = useNav();
  const refused = session.status.token === "refused";
  return (
    <Card>
      <Text size="strong">{t(refused ? "phone.token_refused" : "phone.token_card_title")}</Text>
      {refused ? null : <Text size="small" tone="soft">{t("phone.token_card_help")}</Text>}
      <Button label={t("onboarding.connect")} kind="main" testID="open-token" onPress={() => nav.navigate("Token")} style={{ alignSelf: "flex-start" }} />
    </Card>
  );
}

export function TokenScreen() {
  const session = useSession();
  const nav = useNav();
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const save = async (typed: string) => {
    setBusy(true);
    const failed = await session.setToken(typed);
    setBusy(false);
    if (failed) setProblem(t(PROBLEMS[failed] ?? "token.failed"));
    else {
      session.notify("token.saved");
      nav.goBack();
    }
  };
  const paste = async () => {
    const text = (await clipboardText().catch(() => "")).trim();
    if (!text) return;
    setValue(text);
    setProblem(null);
    await save(text);
  };

  return (
    <Page testID="token-page">
      <Card>
        <Text tone="soft">{t("phone.token_help")}</Text>
        <Button label={t("phone.token_open")} icon="next" onPress={() => void Linking.openURL(TOKEN_PAGE).catch(() => undefined)} />
        <Button label={t("phone.token_paste")} kind="main" busy={busy} onPress={() => void paste()} />
      </Card>
      <Card>
        <Field label={t("token.label")} testID="token" value={value} onChangeText={(text) => { setValue(text); setProblem(null); }} secureTextEntry autoCapitalize="none" autoCorrect={false} />
        {problem ? <Text tone="danger" accessibilityRole="alert">{problem}</Text> : null}
        <Button label={t("token.save")} busy={busy} disabled={!value.trim()} onPress={() => void save(value)} />
      </Card>
      <View>
        <Text size="small" tone="muted">
          {session.status.token === "ok" ? `${t("server.connected")} · ` : ""}{t("phone.token_card_help")}
        </Text>
      </View>
    </Page>
  );
}
