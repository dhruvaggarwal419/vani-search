-- Email users (allow-list), one-time login codes, user sessions, and Kindle-style highlights/notes
CREATE TABLE IF NOT EXISTS users (
  email TEXT PRIMARY KEY COLLATE NOCASE,
  name TEXT, added_by TEXT,
  created TEXT NOT NULL DEFAULT (datetime('now')), last_login TEXT
);
CREATE TABLE IF NOT EXISTS otps (
  email TEXT NOT NULL COLLATE NOCASE, code_hash TEXT NOT NULL,
  created TEXT NOT NULL DEFAULT (datetime('now')), expires TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS otps_email ON otps(email, created);
CREATE TABLE IF NOT EXISTS user_sessions (
  token TEXT PRIMARY KEY, email TEXT NOT NULL COLLATE NOCASE,
  created TEXT NOT NULL DEFAULT (datetime('now')), expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS highlights (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL COLLATE NOCASE,
  doc INTEGER NOT NULL,            -- passage id on the site
  ref TEXT,                        -- e.g. "BG 2.13" (for the notes list)
  text TEXT NOT NULL,              -- the highlighted words
  note TEXT,                       -- the user's note (optional)
  created TEXT NOT NULL DEFAULT (datetime('now')), updated TEXT
);
CREATE INDEX IF NOT EXISTS highlights_user ON highlights(email, doc);
