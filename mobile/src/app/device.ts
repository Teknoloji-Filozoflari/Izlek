/** The Android side: database, Keystore, files, clipboard and links. */

import * as Clipboard from "expo-clipboard";
import * as DocumentPicker from "expo-document-picker";
import { Directory, File, Paths } from "expo-file-system";
import { Image } from "expo-image";
import * as SecureStore from "expo-secure-store";
import * as Sharing from "expo-sharing";
import { openDatabaseSync } from "expo-sqlite";
import { Platform } from "react-native";

import { MAX_FILE_BYTES } from "../core/backup.ts";
import { SqlDisk, type Sql } from "../core/sql.ts";
import type { Disk } from "../core/store.ts";
import type { Copies, Secrets } from "./session.ts";

export function openDisk(): Disk {
  const database = openDatabaseSync("izlek.db");
  const sql: Sql = {
    exec: (text) => database.execSync(text),
    run: (text, ...values) => void database.runSync(text, values),
    all: (text, ...values) => database.getAllSync<Record<string, unknown>>(text, values),
  };
  return new SqlDisk(sql);
}

export const secrets: Secrets = {
  get: (name) => SecureStore.getItemAsync(`izlek.${name}`),
  set: (name, value) =>
    value === null ? SecureStore.deleteItemAsync(`izlek.${name}`) : SecureStore.setItemAsync(`izlek.${name}`, value),
};

const folder = () => new Directory(Paths.document, "yedekler");
const PATTERN = /^izlek-yedek-(\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d)\.json$/;

function writeFile(file: File, text: string): void {
  file.create({ intermediates: true, overwrite: true });
  file.write(text);
}

export const copies: Copies = {
  list() {
    const place = folder();
    if (!place.exists) return [];
    return place.list().flatMap((item) => {
      const made = PATTERN.exec(item.name)?.[1];
      return made ? [{ name: item.name, made }] : [];
    });
  },
  read: (name) => new File(folder(), name).text(),
  write(name, text) {
    // Written under another name first, so a full disk leaves no half copy.
    const draft = new File(folder(), "yaziliyor.tmp");
    writeFile(draft, text);
    draft.moveSync(new File(folder(), name));
  },
  remove: (name) => new File(folder(), name).delete(),
};

/** Hand a file to the app the user picks, such as Drive or a file manager. */
export async function shareText(name: string, text: string): Promise<void> {
  const file = new File(Paths.cache, name);
  writeFile(file, text);
  await Sharing.shareAsync(file.uri, { mimeType: "application/json", dialogTitle: name });
}

/** The text of a file the user picks, or `null` when nothing was picked. */
export async function pickText(): Promise<string | null> {
  const picked = await DocumentPicker.getDocumentAsync({ type: "*/*", copyToCacheDirectory: true });
  const asset = picked.assets?.[0];
  if (picked.canceled || !asset) return null;
  const file = new File(asset.uri);
  try {
    if ((asset.size ?? file.size ?? 0) > MAX_FILE_BYTES) throw new Error("too large");
    return await file.text();
  } finally {
    file.delete();
  }
}

// Kept next to the database, so it stays when the picked file goes.
const pictures = () => new Directory(Paths.document, "gorunum");
const MAX_PHOTO_BYTES = 40_000_000;

export const photoUri = (name: string): string => new File(pictures(), name).uri;

/** Remove the user's backgrounds except the one in use. */
export function clearPhotos(keep: string | null): void {
  const place = pictures();
  if (!place.exists) return;
  for (const item of place.list()) if (item.name !== keep) item.delete();
}

/** Keep a copy of a picture the user picks; `null` when nothing was picked. Fails for a file that is no picture. */
export async function pickPhoto(): Promise<string | null> {
  const picked = await DocumentPicker.getDocumentAsync({ type: "image/*", copyToCacheDirectory: true });
  const asset = picked.assets?.[0];
  if (picked.canceled || !asset) return null;
  const file = new File(asset.uri);
  try {
    if ((asset.size ?? file.size ?? 0) > MAX_PHOTO_BYTES) throw new Error("too large");
    await Image.loadAsync(file.uri, { maxWidth: 64, maxHeight: 64 });
    const name = `foto-${Date.now()}`;
    pictures().create({ intermediates: true, idempotent: true });
    file.copySync(new File(pictures(), name));
    return name;
  } finally {
    file.delete();
  }
}

export const clipboardText = (): Promise<string> => Clipboard.getStringAsync();

export function deviceName(): string {
  const constants = Platform.constants as { Brand?: string; Model?: string };
  const [brand = "", model = ""] = [constants.Brand, constants.Model];
  const name = model.toLowerCase().startsWith(brand.toLowerCase()) ? model : `${brand} ${model}`;
  return name.trim().slice(0, 100) || "Android";
}
