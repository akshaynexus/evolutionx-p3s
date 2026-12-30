import { DurableObject } from "cloudflare:workers";
export { default } from "./worker.mjs";

// This object is only accessible through the Worker's internal binding. There
// is no public counter-write endpoint and no visitor or request table.
const DAY = 86400000;

export class ReleaseStatistics extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS totals (
      day INTEGER, model TEXT, kind TEXT, file TEXT, starts INTEGER, bytes INTEGER,
      PRIMARY KEY (day, model, kind, file)
    ) WITHOUT ROWID`);
    this.sql.exec("CREATE TABLE IF NOT EXISTS sessions (digest TEXT PRIMARY KEY, expires INTEGER NOT NULL)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS collection (id INTEGER PRIMARY KEY, since INTEGER NOT NULL)");
    this.sql.exec("INSERT OR IGNORE INTO collection VALUES (1, ?)", Date.now());
  }

  record(model, kind, file, starts, bytes) {
    const day = Math.floor(Date.now() / DAY);
    if (this.lastCleanup !== day) {
      this.sql.exec("DELETE FROM totals WHERE day < ?", day - 29);
      this.sql.exec("DELETE FROM sessions WHERE expires <= ?", Date.now());
      this.lastCleanup = day;
    }
    this.sql.exec(`INSERT INTO totals VALUES (?, ?, ?, ?, ?, ?)
      ON CONFLICT (day, model, kind, file) DO UPDATE SET
      starts = starts + excluded.starts, bytes = bytes + excluded.bytes`,
      day, model, kind, file, starts, bytes);
  }

  signIn(digest, previous, expires) {
    this.sql.exec("DELETE FROM sessions WHERE expires <= ? OR digest = ?", Date.now(), previous);
    this.sql.exec("INSERT INTO sessions VALUES (?, ?)", digest, expires);
  }

  signOut(digest) {
    this.sql.exec("DELETE FROM sessions WHERE digest = ?", digest);
  }

  report(digest, days) {
    const now = Date.now();
    const [session] = this.sql.exec("SELECT expires FROM sessions WHERE digest = ? AND expires > ?", digest, now);
    if (!session) return null;
    const today = Math.floor(now / DAY);
    const [{ since }] = this.sql.exec("SELECT since FROM collection WHERE id = 1");
    const rows = this.sql.exec(`SELECT day, model, kind, file, starts, bytes FROM totals
      WHERE day BETWEEN ? AND ? ORDER BY day, model, kind, file`, today - days + 1, today).toArray();
    return { now, since, expires: session.expires, rows };
  }
}
