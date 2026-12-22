/** Durable storage: complete or not at all. */

import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

import { NewerDataError, SqlDisk } from "../src/core/sql.ts";
import { Store } from "../src/core/store.ts";
import { openSql } from "./sqlite.ts";

test("a value is there after the app was killed and opened again", (t) => {
  const folder = mkdtempSync(join(tmpdir(), "izlek-"));
  t.after(() => rmSync(folder, { recursive: true }));
  const first = openSql(join(folder, "a.db"));
  const store = new Store(new SqlDisk(first));
  store.write((tx) => {
    tx.set("record", "title:movie:1", { note: "ıİ 🎬" });
    tx.set("record", "gone", true);
    tx.set("detail", "movie:1", { overview: "uzun" });
  });
  store.write((tx) => tx.delete("record", "gone"));
  // Not closed on purpose: a killed app does not close its database.
  const second = openSql(join(folder, "a.db"));
  const again = new Store(new SqlDisk(second));
  assert.deepEqual(again.entries("record"), [["title:movie:1", { note: "ıİ 🎬" }]]);
  assert.deepEqual(again.entries("detail"), [], "details are not loaded into memory");
  assert.deepEqual(again.get("detail", "movie:1"), { overview: "uzun" });
  first.close();
  second.close();
});

test("a failing write changes nothing", () => {
  const sql = openSql();
  const store = new Store(new SqlDisk(sql));
  store.write((tx) => tx.set("a", "1", 1));
  let told = 0;
  store.subscribe(() => (told += 1));
  assert.throws(() => store.write((tx) => {
    tx.set("a", "1", 2);
    throw new Error("yarıda kaldı");
  }));
  assert.equal(store.get("a", "1"), 1);

  const failing = new Store({
    load: () => [], read: () => null, commit: () => { throw new Error("disk dolu"); },
  });
  assert.throws(() => failing.write((tx) => tx.set("a", "1", 2)), /disk dolu/);
  assert.equal(failing.get("a", "1"), undefined);
  assert.equal(told, 0);
});

test("a transaction sees its own changes", () => {
  const store = new Store(new SqlDisk(openSql()));
  store.write((tx) => {
    tx.set("a", "1", 1);
    tx.set("a", "2", 2);
  });
  store.write((tx) => {
    tx.delete("a", "1");
    tx.set("a", "3", 3);
    assert.deepEqual(tx.entries("a"), [["2", 2], ["3", 3]]);
    assert.equal(tx.get("a", "1"), undefined);
    tx.clear("a");
  });
  assert.deepEqual(store.entries("a"), []);
});

test("data of a newer app is not opened", () => {
  const sql = openSql();
  sql.exec("PRAGMA user_version = 99");
  assert.throws(() => new SqlDisk(sql), NewerDataError);
});
