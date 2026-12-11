-- D1 schema for the Desktop Pests site (wrangler d1 execute desktoppests --remote --file=schema.sql)
CREATE TABLE IF NOT EXISTS signups (
  email      TEXT PRIMARY KEY,
  consent    INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  source     TEXT
);
