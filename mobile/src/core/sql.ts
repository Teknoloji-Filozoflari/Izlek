/** The store's table, written once for the phone's SQLite and the tests' one. */

import type { Change, Disk } from "./store.ts";

export interface Sql {
  exec(sql: string): void;
  run(sql: string, ...values: (string | number)[]): void;
  all(sql: string, ...values: (string | number)[]): Record<string, unknown>[];
}

const SCHEMA = 1;

export class NewerDataError extends Error {}

export class SqlDisk implements Disk {
  private readonly sql: Sql;

  constructor(sql: Sql) {
    this.sql = sql;
    const version = Number(sql.all("PRAGMA user_version")[0]?.["user_version"] ?? 0);
    if (version > SCHEMA) throw new NewerDataError("This library was opened by a newer İzlek.");
    sql.exec("PRAGMA journal_mode = WAL");
    sql.exec("PRAGMA synchronous = FULL");
    sql.exec(
      "CREATE TABLE IF NOT EXISTS item (" +
        "space TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, " +
        "PRIMARY KEY (space, key)) WITHOUT ROWID",
    );
    sql.exec(`PRAGMA user_version = ${SCHEMA}`);
  }

  *load(except: readonly string[]): Iterable<readonly [string, string, string]> {
    const marks = except.map(() => "?").join(", ");
    for (const row of this.sql.all(
      `SELECT space, key, value FROM item WHERE space NOT IN (${marks})`,
      ...except,
    )) {
      yield [String(row["space"]), String(row["key"]), String(row["value"])];
    }
  }

  read(space: string, key: string): string | null {
    const row = this.sql.all("SELECT value FROM item WHERE space = ? AND key = ?", space, key)[0];
    return row ? String(row["value"]) : null;
  }

  commit(changes: readonly Change[]): void {
    this.sql.exec("BEGIN IMMEDIATE");
    try {
      for (const [space, key, value] of changes) {
        if (value === null) this.sql.run("DELETE FROM item WHERE space = ? AND key = ?", space, key);
        else this.sql.run("INSERT OR REPLACE INTO item (space, key, value) VALUES (?, ?, ?)", space, key, value);
      }
      this.sql.exec("COMMIT");
    } catch (error) {
      this.sql.exec("ROLLBACK");
      throw error;
    }
  }
}
