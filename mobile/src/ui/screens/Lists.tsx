import type { RouteProp } from "@react-navigation/native";
import { useEffect, useState } from "react";
import { FlatList, Pressable, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { allLists, createList, deleteList, moveInList, nameOf, NameError, renameList, setInList, splitMedia } from "../../core/library.ts";
import { metaOf } from "../../core/meta.ts";
import type { List } from "../../core/records.ts";
import type { Tx } from "../../core/store.ts";
import { useSession } from "../context.tsx";
import { t } from "../i18n.ts";
import { useNav, type Screens } from "../nav.ts";
import { Button, Confirm, Empty, Field, Group, IconButton, Page, Poster, Row, Sheet, Text } from "../parts.tsx";
import { SPACE, useTheme } from "../theme.ts";

/** Ask for a list's name until it is one that can be used. */
function NameSheet({ open, title, start, onClose, work }: {
  open: boolean; title: string; start: string; onClose: () => void; work: (tx: Tx, name: string) => void;
}) {
  const session = useSession();
  const [name, setName] = useState(start);
  const [wrong, setWrong] = useState(false);
  useEffect(() => {
    if (!open) return;
    setName(start);
    setWrong(false);
  }, [open, start]);
  const save = () => {
    let ok = true;
    session.edit((tx) => {
      try {
        work(tx, name);
      } catch (error) {
        if (!(error instanceof NameError)) throw error;
        ok = false;
      }
    });
    if (ok) onClose();
    else setWrong(true);
  };
  return (
    <Sheet open={open} title={title} onClose={onClose}>
      <View style={{ paddingHorizontal: 20, gap: 12 }}>
        <Field label={t("lists.name_ph")} testID="list-name" autoFocus value={name} onChangeText={(text) => { setName(text); setWrong(false); }} onSubmitEditing={() => { if (name.trim()) save(); }} />
        {wrong ? <Text size="small" tone="danger">{t("phone.name_taken")}</Text> : null}
        <Button label={t("common.save")} kind="main" disabled={!name.trim()} onPress={save} />
      </View>
    </Sheet>
  );
}

export function ListsScreen() {
  const session = useSession();
  const nav = useNav();
  const [adding, setAdding] = useState(false);
  const lists = allLists(session.store);
  return (
    <Page>
      <Button label={t("phone.new_list")} icon="plus" kind="main" testID="new-list" onPress={() => setAdding(true)} />
      {lists.length ? (
        <Group>
          {lists.map(({ id, list }) => <Row key={id} icon="list" title={list.name} detail={t("backup.titles", { count: list.items.length })} onPress={() => nav.navigate("List", { id })} />)}
        </Group>
      ) : <Empty title={t("phone.no_lists")} />}
      <NameSheet open={adding} title={t("phone.new_list")} start="" onClose={() => setAdding(false)} work={createList} />
    </Page>
  );
}

export function ListScreen({ route }: { route: RouteProp<Screens, "List"> }) {
  const { id } = route.params;
  const session = useSession();
  const colors = useTheme();
  const nav = useNav();
  const insets = useSafeAreaInsets();
  const [editing, setEditing] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const { store } = session;
  const list = store.get<List>("record", `list:${id}`);
  const name = list?.name ?? "";
  useEffect(() => nav.setOptions({ title: name } as object), [nav, name]);
  if (!list) return <Empty title={t("phone.no_lists")} />;
  return (
    <View style={{ flex: 1, backgroundColor: colors.background }}>
      <FlatList
        data={list.items}
        keyExtractor={(item) => item.media}
        contentContainerStyle={{ paddingBottom: insets.bottom + 32, gap: 4 }}
        ListHeaderComponent={
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, padding: SPACE }}>
            <Button label={t("common.change")} icon="pencil" selected={editing} onPress={() => setEditing(!editing)} />
            {editing ? (
              <>
                <Button label={t("lists.rename")} onPress={() => setRenaming(true)} />
                <Button label={t("lists.delete_title")} kind="danger" icon="trash" onPress={() => setDeleting(true)} />
              </>
            ) : null}
          </View>
        }
        ListEmptyComponent={<Empty title={t("phone.list_empty")} />}
        renderItem={({ item, index }) => {
          const title = nameOf(store, item.media);
          const { kind, id: number } = splitMedia(item.media);
          return (
            <View style={{ flexDirection: "row", alignItems: "center", paddingLeft: SPACE, paddingRight: 8 }}>
              <Pressable accessibilityRole="button" onPress={() => nav.navigate("Title", { kind, id: number })} style={({ pressed }) => ({ flex: 1, flexDirection: "row", alignItems: "center", gap: 14, paddingVertical: 6, opacity: pressed ? 0.7 : 1 })}>
                <Poster path={metaOf(store, item.media)?.poster} name={title} width={48} size="w185" />
                <View style={{ flex: 1 }}>
                  <Text size="strong" numberOfLines={2}>{title}</Text>
                  <Text size="small" tone="muted">{t(kind === "tv" ? "common.show" : "common.movie")}</Text>
                </View>
              </Pressable>
              {editing ? (
                <>
                  <IconButton icon="up" disabled={index === 0} label={t("lists.move_up", { name: title })} onPress={() => session.edit((tx) => moveInList(tx, id, item.media, -1))} />
                  <IconButton icon="down" disabled={index === list.items.length - 1} label={t("lists.move_down", { name: title })} onPress={() => session.edit((tx) => moveInList(tx, id, item.media, 1))} />
                  <IconButton icon="close" color={colors.danger} label={`${title}: ${t("lists.remove")}`} onPress={() => session.edit((tx) => setInList(tx, id, item.media, false))} />
                </>
              ) : null}
            </View>
          );
        }}
      />
      <NameSheet open={renaming} title={t("lists.rename")} start={name} onClose={() => setRenaming(false)} work={(tx, typed) => renameList(tx, id, typed)} />
      <Confirm open={deleting} title={t("lists.delete_title")} detail={t("phone.list_delete_help")} action={t("common.delete")} danger onClose={() => setDeleting(false)} onAccept={() => { session.edit((tx) => deleteList(tx, id)); nav.goBack(); }} />
    </View>
  );
}
