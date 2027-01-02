import { DurableObject } from "cloudflare:workers";
export { default } from "./worker.mjs";

// This object is only accessible through the Worker's internal binding. There
// is no public counter-write endpoint and no visitor or request table.
const DAY = 86400000;
const PASTE_TTL = 30 * DAY;
const REPORT_TTL = 180 * DAY;
const MAX_PASTES = 500;
const MAX_REPORTS = 500;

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
    this.sql.exec(`CREATE TABLE IF NOT EXISTS pastes (
      id TEXT PRIMARY KEY, created INTEGER NOT NULL, content TEXT NOT NULL,
      visibility TEXT NOT NULL DEFAULT 'public'
    )`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS reports (
      id TEXT PRIMARY KEY, created INTEGER NOT NULL, model TEXT NOT NULL, build TEXT NOT NULL,
      kernel TEXT NOT NULL, category TEXT NOT NULL, root TEXT NOT NULL, title TEXT NOT NULL,
      details TEXT NOT NULL, paste_id TEXT NOT NULL, source TEXT NOT NULL, status TEXT NOT NULL,
      severity TEXT NOT NULL DEFAULT '', reproducibility TEXT NOT NULL DEFAULT '',
      install_type TEXT NOT NULL DEFAULT '', feature TEXT NOT NULL DEFAULT '',
      variant TEXT NOT NULL DEFAULT '', device_meta TEXT NOT NULL DEFAULT ''
    )`);
    for (const stmt of [
      "ALTER TABLE pastes ADD COLUMN visibility TEXT NOT NULL DEFAULT 'public'",
      "ALTER TABLE reports ADD COLUMN severity TEXT NOT NULL DEFAULT ''",
      "ALTER TABLE reports ADD COLUMN reproducibility TEXT NOT NULL DEFAULT ''",
      "ALTER TABLE reports ADD COLUMN install_type TEXT NOT NULL DEFAULT ''",
      "ALTER TABLE reports ADD COLUMN feature TEXT NOT NULL DEFAULT ''",
      "ALTER TABLE reports ADD COLUMN variant TEXT NOT NULL DEFAULT ''",
      "ALTER TABLE reports ADD COLUMN device_meta TEXT NOT NULL DEFAULT ''",
    ]) {
      try { this.sql.exec(stmt); } catch { /* Column already exists. */ }
    }
    this.sql.exec("INSERT OR IGNORE INTO collection VALUES (1, ?)", Date.now());
  }

  record(model, kind, file, starts, bytes) {
    const day = Math.floor(Date.now() / DAY);
    if (this.lastCleanup !== day) {
      this.sql.exec("DELETE FROM totals WHERE day < ?", day - 29);
      this.sql.exec("DELETE FROM sessions WHERE expires <= ?", Date.now());
      this.sql.exec("DELETE FROM pastes WHERE created < ?", Date.now() - PASTE_TTL);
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

  hasSession(digest) {
    if (!digest) return false;
    const [session] = this.sql.exec("SELECT expires FROM sessions WHERE digest = ? AND expires > ?", digest, Date.now());
    return !!session;
  }

  createPaste(id, content, visibility = "public") {
    const now = Date.now();
    this.sql.exec("DELETE FROM pastes WHERE created < ?", now - PASTE_TTL);
    this.sql.exec("DELETE FROM pastes WHERE id IN (SELECT id FROM pastes ORDER BY created DESC LIMIT -1 OFFSET ?)", MAX_PASTES - 1);
    this.sql.exec("INSERT INTO pastes VALUES (?, ?, ?, ?)", id, now, content, visibility === "admin" ? "admin" : "public");
    return { id, created: now, visibility: visibility === "admin" ? "admin" : "public" };
  }

  getPaste(id) {
    const now = Date.now();
    const [row] = this.sql.exec("SELECT content, created, visibility FROM pastes WHERE id = ? AND created >= ?", id, now - PASTE_TTL);
    return row ?? null;
  }

  createReport(entry) {
    const now = Date.now();
    this.sql.exec("DELETE FROM reports WHERE created < ?", now - REPORT_TTL);
    this.sql.exec("DELETE FROM reports WHERE id IN (SELECT id FROM reports ORDER BY created DESC LIMIT -1 OFFSET ?)", MAX_REPORTS - 1);
    this.sql.exec(
      "INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?)",
      entry.id, now, entry.model, entry.build, entry.kernel, entry.category,
      entry.root, entry.title, entry.details, entry.pasteId, entry.source,
      entry.severity ?? "", entry.reproducibility ?? "", entry.installType ?? "",
      entry.feature ?? "", entry.variant ?? "", entry.deviceMeta ?? "",
    );
    return { id: entry.id, created: now, status: "open" };
  }

  listReportsAdmin() {
    return this.sql.exec(`SELECT id, created, model, variant, build, kernel, category, root, title, details,
      paste_id, source, status, severity, reproducibility, install_type, feature, device_meta
      FROM reports ORDER BY CASE WHEN status = 'open' THEN 0 ELSE 1 END, created DESC LIMIT 100`).toArray();
  }

  setReportStatus(digest, id, status) {
    const now = Date.now();
    const [session] = this.sql.exec("SELECT expires FROM sessions WHERE digest = ? AND expires > ?", digest, now);
    if (!session) return null;
    if (!["open", "resolved"].includes(status)) return false;
    this.sql.exec("UPDATE reports SET status = ? WHERE id = ?", status, id);
    return true;
  }

  report(digest, days) {
    const now = Date.now();
    const [session] = this.sql.exec("SELECT expires FROM sessions WHERE digest = ? AND expires > ?", digest, now);
    if (!session) return null;
    const today = Math.floor(now / DAY);
    const [{ since }] = this.sql.exec("SELECT since FROM collection WHERE id = 1");
    const rows = this.sql.exec(`SELECT day, model, kind, file, starts, bytes FROM totals
      WHERE day BETWEEN ? AND ? ORDER BY day, model, kind, file`, today - days + 1, today).toArray();
    const reports = this.listReportsAdmin();
    return { now, since, expires: session.expires, rows, reports };
  }
}
