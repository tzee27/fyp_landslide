CREATE TABLE IF NOT EXISTS reports (
 id TEXT PRIMARY KEY, source TEXT NOT NULL, source_id TEXT NOT NULL,
 url TEXT NOT NULL, title TEXT NOT NULL, description TEXT,
 report_date TEXT, occurrence_date TEXT, locality TEXT, state TEXT,
 latitude REAL, longitude REAL, location_precision TEXT NOT NULL,
 verification_status TEXT NOT NULL, ml_eligible INTEGER NOT NULL DEFAULT 0,
 is_mock INTEGER NOT NULL DEFAULT 0, content_hash TEXT NOT NULL,
 first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, update_count INTEGER NOT NULL DEFAULT 0,
 UNIQUE(source,source_id)
);
CREATE TABLE IF NOT EXISTS report_changes (
 id INTEGER PRIMARY KEY AUTOINCREMENT, report_id TEXT NOT NULL, old_hash TEXT,
 new_hash TEXT NOT NULL, changed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_logs (
 run_id TEXT PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
 mode TEXT NOT NULL, fetched INTEGER NOT NULL DEFAULT 0,
 added INTEGER NOT NULL DEFAULT 0, updated INTEGER NOT NULL DEFAULT 0,
 unchanged INTEGER NOT NULL DEFAULT 0, error TEXT
);
CREATE INDEX IF NOT EXISTS ix_reports_time ON reports(report_date);
CREATE INDEX IF NOT EXISTS ix_reports_location ON reports(state,locality);
CREATE TABLE IF NOT EXISTS refresh_jobs (
 kind TEXT NOT NULL, slot TEXT NOT NULL, state TEXT NOT NULL, owner TEXT NOT NULL,
 started TEXT NOT NULL, updated TEXT NOT NULL, attempts INTEGER NOT NULL,
 detail TEXT, PRIMARY KEY(kind,slot)
);
CREATE TABLE IF NOT EXISTS refresh_events (
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, slot TEXT NOT NULL,
 at TEXT NOT NULL, state TEXT NOT NULL, detail TEXT
);
CREATE INDEX IF NOT EXISTS refresh_history ON refresh_events(kind,state,at);
CREATE TABLE IF NOT EXISTS artifact_blobs (digest TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS large_artifacts (digest TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS publications (slot TEXT PRIMARY KEY, published TEXT NOT NULL, manifest TEXT NOT NULL);
-- Restricted research objects are deliberately separate from publicly readable blobs.
CREATE TABLE IF NOT EXISTS research_blobs (digest TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS research_releases (version TEXT PRIMARY KEY, published TEXT NOT NULL, manifest TEXT NOT NULL);
