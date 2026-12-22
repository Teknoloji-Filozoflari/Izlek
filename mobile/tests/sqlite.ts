/** Node's SQLite behind the same small interface as the phone's. */

import { DatabaseSync } from "node:sqlite";

import type { Sql } from "../src/core/sql.ts";

export function openSql(path = ":memory:"): Sql & { close(): void } {
  const database = new DatabaseSync(path);
  return {
    exec: (sql) => database.exec(sql),
    run: (sql, ...values) => void database.prepare(sql).run(...values),
    all: (sql, ...values) => database.prepare(sql).all(...values) as Record<string, unknown>[],
    close: () => database.close(),
  };
}
