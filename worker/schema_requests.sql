-- "Request access" from devotees; an administrator approves or rejects
CREATE TABLE IF NOT EXISTS access_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL COLLATE NOCASE, name TEXT, remarks TEXT,
  created TEXT NOT NULL DEFAULT (datetime('now')),
  status TEXT NOT NULL DEFAULT 'pending',      -- pending | approved | rejected
  decided_by TEXT, decided TEXT, who TEXT
);
CREATE INDEX IF NOT EXISTS access_requests_status ON access_requests(status, id);
