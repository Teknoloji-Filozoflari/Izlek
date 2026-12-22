import { useState } from "react";

import { pickText, shareText } from "../../app/device";
import { BackupError, type Summary } from "../../core/backup.ts";
import { localDay, type Obj } from "../../core/json.ts";
import { useSession } from "../context.tsx";
import { momentText, t } from "../i18n.ts";
import { Button, Card, Confirm, Group, Page, Row, Text } from "../parts.tsx";

const MESSAGES = { not_izlek: "phone.not_izlek", newer: "phone.newer_file", broken: "phone.broken_file" };
const momentOf = (made: string): string => `${made.slice(0, 11)}${made.slice(11).replace(/-/g, ":")}`;

export function BackupScreen() {
  const session = useSession();
  const [found, setFound] = useState<{ document: Obj; summary: Summary } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const copies = session.copies();

  const look = async (read: () => Promise<string | null>) => {
    setProblem(null);
    setBusy(true);
    try {
      const text = await read();
      if (text !== null) setFound(session.inspect(text));
    } catch (error) {
      setProblem(error instanceof BackupError ? t(MESSAGES[error.code], { where: error.message }) : t("phone.file_failed"));
    } finally {
      setBusy(false);
    }
  };
  const send = async (name: string, read: () => Promise<string>) => {
    setProblem(null);
    try {
      await shareText(name, await read());
    } catch {
      setProblem(t("phone.file_failed"));
    }
  };

  return (
    <Page>
      <Card>
        <Text tone="soft">{t("phone.backup_help")}</Text>
        <Button label={t("phone.share_file")} icon="file" kind="main" testID="export" onPress={() => void send(`izlek-yedek-${localDay()}.json`, async () => session.exportText())} />
        <Button label={t("phone.open_file")} busy={busy} testID="import" onPress={() => void look(pickText)} />
        {problem ? <Text tone="danger" accessibilityRole="alert">{problem}</Text> : null}
      </Card>
      <Text size="title" accessibilityRole="header">{t("phone.copies")}</Text>
      <Text size="small" tone="muted">{t("phone.copies_help")}</Text>
      {copies.length ? copies.map((copy) => (
        <Group key={copy.name}>
          <Row title={momentText(momentOf(copy.made))} />
          <Row title={t("phone.share_file")} tone="accent" onPress={() => void send(copy.name, () => session.readCopy(copy.name))} />
          <Row title={t("backup.restore")} tone="accent" onPress={() => void look(() => session.readCopy(copy.name))} />
        </Group>
      )) : <Text tone="soft">{t("phone.no_copies")}</Text>}
      <Confirm
        open={found !== null}
        title={t("backup.restore")}
        detail={found ? `${t("settings.import_counts", { movies: found.summary.movies, shows: found.summary.shows, episodes: found.summary.episodes })} · ${t("backup.lists", { count: found.summary.lists })}\n\n${t("phone.backup_help")}` : ""}
        action={t("phone.join")}
        onClose={() => setFound(null)}
        onAccept={() => { if (found && session.restore(found.document)) session.notify("phone.joined"); }}
      />
    </Page>
  );
}
