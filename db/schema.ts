import { sqliteTable, text } from "drizzle-orm/sqlite-core";
export const shioriGreetings = sqliteTable("shiori_greetings", {
  period: text("period").primaryKey(),
  attemptDay: text("attempt_day").notNull(),
  batchDay: text("batch_day"),
  lines: text("lines")
});
