/**
 * The app without its screens: one JSON command per line in, one answer out.
 * `scripts/phone_smoke.py` pairs it with the real server and the desktop.
 */

import { createInterface } from "node:readline";

import { backupText, importBackup, readBackup } from "../src/core/backup.ts";
import { openConflicts, resolveConflict, SyncEngine } from "../src/core/engine.ts";
import type { Json, Obj } from "../src/core/json.ts";
import * as library from "../src/core/library.ts";
import { ServerClient, ServerError } from "../src/core/server.ts";
import { SqlDisk } from "../src/core/sql.ts";
import { Store, type Tx } from "../src/core/store.ts";
import { openSql } from "./sqlite.ts";

const store = new Store(new SqlDisk(openSql(process.argv[2])));
let engine: SyncEngine | null = null;

type Action = "setStatus" | "setFavorite" | "setRating" | "setNote" | "setEpisode" | "createList" | "deleteList" | "setInList" | "moveInList" | "renameList";

async function answer(command: string, args: Json[]): Promise<Json> {
  switch (command) {
    case "connect": {
      const [address, password, name] = args as string[];
      const token = await new ServerClient(address ?? "").connect(password ?? "", name ?? "");
      engine = new SyncEngine(store, new ServerClient(address ?? "", token), async () => {});
      return null;
    }
    case "sync":
      return (await engine?.sync(args[0] === true)) as unknown as Json;
    case "records":
      return Object.fromEntries(store.entries<Obj>("record"));
    case "conflicts":
      return openConflicts(store) as unknown as Json;
    case "resolve":
      store.write((tx) => openConflicts(tx).forEach((item) => resolveConflict(tx, item, args[0] as "local" | "server")));
      return null;
    case "export":
      return backupText(store, "1.5.0");
    case "import":
      store.write((tx) => importBackup(tx, readBackup(args[0] as string)));
      return null;
    default: {
      const action = library[command as Action] as (tx: Tx, ...values: Json[]) => Json | undefined;
      return store.write((tx) => action(tx, ...args)) ?? null;
    }
  }
}

for await (const line of createInterface({ input: process.stdin })) {
  const [command, ...args] = JSON.parse(line) as [string, ...Json[]];
  let result: Obj;
  try {
    result = { ok: await answer(command, args) };
  } catch (error) {
    result = { error: error instanceof ServerError ? error.code : String(error) };
  }
  console.log(JSON.stringify(result));
}
