import { useCallback, useEffect, useState } from "react";
import { Linking, View } from "react-native";

import type { Device } from "../../core/server.ts";
import { useSession } from "../context.tsx";
import { momentText, t } from "../i18n.ts";
import { useNav } from "../nav.ts";
import { Button, Card, Confirm, Field, Group, Page, Row, Text } from "../parts.tsx";

const GUIDE = "https://github.com/Teknoloji-Filozoflari/Izlek/blob/main/docs/server.md";

function Connect({ again }: { again: boolean }) {
  const session = useSession();
  const { server } = session.status;
  const [address, setAddress] = useState(server.address ?? "");
  const [password, setPassword] = useState("");
  const connect = async () => {
    if (await session.connect(again ? server.address ?? "" : address, password)) setPassword("");
  };
  return (
    <Card>
      {again ? null : (
        <Field label={t("server.address")} testID="server-address" placeholder={t("server.address_ph")} value={address} onChangeText={setAddress} autoCapitalize="none" autoCorrect={false} keyboardType="url" />
      )}
      <Field label={t("server.password")} testID="server-password" value={password} onChangeText={setPassword} secureTextEntry autoCapitalize="none" autoCorrect={false} />
      {server.problem ? <Text tone="danger" accessibilityRole="alert" testID="server-problem">{t(`server.error.${server.problem}`)}</Text> : null}
      <Button label={t(server.busy ? "server.connecting" : "server.connect")} kind="main" busy={server.busy} disabled={!password || (!again && !address.trim())} testID="server-connect" onPress={() => void connect()} />
      {again ? null : <Text size="small" tone="muted">{t("server.first_hint")}</Text>}
    </Card>
  );
}

function Deletion() {
  const session = useSession();
  const { deletion, busy } = session.status.server;
  if (!deletion) return null;
  return (
    <Card>
      <Text size="strong" tone="warning">{t(deletion.onServer ? "server.delete_on_server" : "server.delete_here", { count: deletion.count, total: deletion.total })}</Text>
      <Text size="small" tone="soft">{t("server.delete_help")}</Text>
      <Button label={t("server.delete_confirm")} kind="danger" busy={busy} testID="allow-deletion" onPress={() => void session.sync(true)} />
    </Card>
  );
}

function Devices() {
  const session = useSession();
  const [devices, setDevices] = useState<Device[]>([]);
  const last = session.lastSync();
  const load = useCallback(() => void session.devices().then(setDevices).catch(() => undefined), [session]);
  useEffect(load, [load, last]);
  if (!devices.length) return null;
  return (
    <View style={{ gap: 10 }}>
      <Text size="title" accessibilityRole="header">{t("server.devices")}</Text>
      <Group>
        {devices.map((device) => (
          <Row
            key={device.id}
            title={device.name}
            detail={device.current ? t("server.this_device") : t("server.last_seen", { when: momentText(device.last_seen_at) })}
            right={device.current ? <View /> : (
              <Button label={t("server.remove")} kind="danger" onPress={() => void session.removeDevice(device.id).then(load).catch(() => session.notify("server.error.unreachable"))} />
            )}
          />
        ))}
      </Group>
    </View>
  );
}

export function ServerScreen() {
  const session = useSession();
  const nav = useNav();
  const [leaving, setLeaving] = useState(false);
  const { server, fill } = session.status;
  const conflicts = session.conflicts().length;

  if (server.address === null) {
    return (
      <Page testID="server-page">
        <Text tone="soft">{t("phone.server_help")}</Text>
        <Connect again={false} />
        <Button label={t("server.setup_guide")} kind="quiet" onPress={() => void Linking.openURL(GUIDE).catch(() => undefined)} />
      </Page>
    );
  }
  const waiting = session.waiting();
  const state = server.busy ? "syncing" : server.needsPassword || server.deletion || conflicts ? "attention"
    : server.problem ? (waiting ? "offline_waiting" : "offline") : "connected";
  return (
    <Page testID="server-page">
      <Card>
        <Text size="title" testID="server-state">{t(`server.${state}`)}</Text>
        <Text tone="soft">{server.address}</Text>
        <Text size="small" tone="muted" testID="server-last">{t("server.last_sync", { when: momentText(session.lastSync()) })}</Text>
        {waiting ? <Text size="small" tone="muted">{t("phone.waiting", { count: waiting })}</Text> : null}
        {fill ? <Text size="small" tone="muted">{t("server.filling", fill)}</Text> : null}
        {server.problem && !server.needsPassword ? <Text tone="danger" accessibilityRole="alert">{t(`server.error.${server.problem}`)}</Text> : null}
        {server.needsPassword || server.deletion ? null : <Button label={t("server.sync_now")} busy={server.busy} testID="sync-now" onPress={() => void session.sync()} />}
      </Card>
      {server.needsPassword ? <Connect again /> : null}
      <Deletion />
      {conflicts ? <Group><Row icon="info" title={t("server.conflicts_waiting", { count: conflicts })} detail={t("server.review")} onPress={() => nav.navigate("Conflicts")} /></Group> : null}
      {server.needsPassword ? null : <Devices />}
      <Card>
        <Text size="small" tone="soft">{t("server.disconnect_help")}</Text>
        <Button label={t("server.disconnect")} kind="danger" disabled={server.busy} testID="disconnect" onPress={() => setLeaving(true)} />
      </Card>
      <Confirm open={leaving} title={t("server.disconnect")} detail={t("server.disconnect_help")} action={t("server.disconnect")} danger onClose={() => setLeaving(false)} onAccept={() => void session.disconnect()} />
    </Page>
  );
}
