PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  display_name TEXT NOT NULL,
  color TEXT,
  must_change_password INTEGER NOT NULL DEFAULT 1 CHECK (must_change_password IN (0, 1)),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
  email_verified INTEGER NOT NULL DEFAULT 0 CHECK (email_verified IN (0, 1)),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS trips (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  start_date TEXT NOT NULL,
  end_date TEXT NOT NULL,
  travelers INTEGER NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('planned', 'traveling', 'completed')),
  source_updated_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  guide_public INTEGER NOT NULL DEFAULT 1 CHECK (guide_public IN (0, 1)),
  itinerary_public INTEGER NOT NULL DEFAULT 0 CHECK (itinerary_public IN (0, 1))
);

CREATE TABLE IF NOT EXISTS trip_members (
  id TEXT PRIMARY KEY,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('owner', 'member', 'viewer')),
  family TEXT CHECK (family IN ('A', 'B') OR family IS NULL),
  nickname TEXT,
  color TEXT,
  joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (trip_id, user_id)
);

CREATE TABLE IF NOT EXISTS days (
  id TEXT PRIMARY KEY,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  day_number INTEGER NOT NULL,
  date TEXT NOT NULL,
  city TEXT NOT NULL,
  title TEXT NOT NULL,
  UNIQUE (trip_id, day_number),
  UNIQUE (trip_id, date)
);

CREATE TABLE IF NOT EXISTS places (
  id TEXT PRIMARY KEY,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  source_key TEXT NOT NULL,
  name TEXT NOT NULL,
  latitude REAL,
  longitude REAL,
  introduction TEXT,
  UNIQUE (trip_id, source_key)
);

CREATE TABLE IF NOT EXISTS planned_events (
  id TEXT PRIMARY KEY,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  day_id TEXT NOT NULL REFERENCES days(id) ON DELETE CASCADE,
  sort_order INTEGER NOT NULL,
  time_text TEXT NOT NULL,
  content TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS actual_events (
  id TEXT PRIMARY KEY,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  day_id TEXT REFERENCES days(id) ON DELETE SET NULL,
  capture_id TEXT REFERENCES captures(id) ON DELETE SET NULL,
  occurred_at TEXT NOT NULL,
  time_text TEXT,
  content TEXT NOT NULL,
  latitude REAL,
  longitude REAL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS captures (
  id TEXT PRIMARY KEY,
  client_id TEXT NOT NULL UNIQUE,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  day_id TEXT REFERENCES days(id) ON DELETE SET NULL,
  kind TEXT NOT NULL CHECK (kind IN ('voice', 'photo', 'text', 'expense', 'guide')),
  occurred_at TEXT NOT NULL,
  latitude REAL,
  longitude REAL,
  location_name TEXT,
  text_content TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  sensitive INTEGER NOT NULL DEFAULT 0 CHECK (sensitive IN (0, 1)),
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed')),
  created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_captures_inbox
  ON captures(trip_id, occurred_at DESC, kind, status);

CREATE TABLE IF NOT EXISTS media_assets (
  id TEXT PRIMARY KEY,
  client_id TEXT NOT NULL UNIQUE,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  day_id TEXT REFERENCES days(id) ON DELETE SET NULL,
  capture_id TEXT REFERENCES captures(id) ON DELETE SET NULL,
  owner_id TEXT REFERENCES users(id) ON DELETE SET NULL,
  source_device TEXT NOT NULL,
  source_type TEXT NOT NULL CHECK (source_type IN ('phone', 'camera')),
  original_filename TEXT NOT NULL,
  original_path TEXT,
  preview_path TEXT,
  thumbnail_path TEXT,
  taken_at TEXT,
  uploaded_at TEXT,
  latitude REAL,
  longitude REAL,
  location_name TEXT,
  checksum TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  file_size INTEGER NOT NULL,
  is_raw INTEGER NOT NULL DEFAULT 0 CHECK (is_raw IN (0, 1)),
  is_favorite INTEGER NOT NULL DEFAULT 0 CHECK (is_favorite IN (0, 1)),
  sensitive INTEGER NOT NULL DEFAULT 0 CHECK (sensitive IN (0, 1)),
  caption TEXT,
  tags_json TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'uploading' CHECK (status IN ('uploading', 'verified', 'failed')),
  upload_part_size INTEGER NOT NULL,
  upload_parts_json TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS voice_transcripts (
  id TEXT PRIMARY KEY,
  capture_id TEXT NOT NULL UNIQUE REFERENCES captures(id) ON DELETE CASCADE,
  raw_media_id TEXT NOT NULL REFERENCES media_assets(id) ON DELETE RESTRICT,
  raw_text TEXT,
  edited_text TEXT,
  provider TEXT,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS expenses (
  id TEXT PRIMARY KEY,
  client_id TEXT NOT NULL UNIQUE,
  capture_id TEXT UNIQUE REFERENCES captures(id) ON DELETE SET NULL,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  day_id TEXT REFERENCES days(id) ON DELETE SET NULL,
  occurred_at TEXT NOT NULL,
  title TEXT NOT NULL,
  category TEXT,
  place_id TEXT REFERENCES places(id) ON DELETE SET NULL,
  original_amount REAL NOT NULL,
  original_currency TEXT NOT NULL,
  exchange_rate REAL NOT NULL,
  base_amount_cny REAL NOT NULL,
  actual_amount_cny REAL,
  payer_id TEXT REFERENCES users(id) ON DELETE SET NULL,
  split_method TEXT NOT NULL DEFAULT 'equal' CHECK (split_method IN ('equal', 'family', 'exact', 'percentage', 'shares')),
  payment_method TEXT CHECK (payment_method IN ('cash', 'credit_card', 'debit_card', 'mobile_pay')),
  receipt_media_id TEXT REFERENCES media_assets(id) ON DELETE SET NULL,
  note TEXT,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed')),
  created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS expense_splits (
  id TEXT PRIMARY KEY,
  expense_id TEXT NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  amount_cny REAL,
  percentage REAL,
  shares REAL,
  UNIQUE (expense_id, user_id)
);

CREATE TABLE IF NOT EXISTS expense_rate_history (
  id TEXT PRIMARY KEY,
  client_id TEXT NOT NULL UNIQUE,
  expense_id TEXT NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
  old_rate REAL NOT NULL,
  new_rate REAL NOT NULL,
  old_base_amount_cny REAL NOT NULL,
  new_base_amount_cny REAL NOT NULL,
  changed_by TEXT REFERENCES users(id) ON DELETE SET NULL,
  changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS guide_sessions (
  id TEXT PRIMARY KEY,
  client_id TEXT NOT NULL UNIQUE,
  capture_id TEXT UNIQUE REFERENCES captures(id) ON DELETE SET NULL,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  place_id TEXT REFERENCES places(id) ON DELETE SET NULL,
  content TEXT,
  sources_json TEXT NOT NULL DEFAULT '[]',
  confidence REAL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS journal_entries (
  id TEXT PRIMARY KEY,
  client_id TEXT NOT NULL UNIQUE,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  day_id TEXT REFERENCES days(id) ON DELETE SET NULL,
  title TEXT,
  content TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed')),
  published_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility IN ('public', 'members', 'private'))
);

CREATE TABLE IF NOT EXISTS daily_summaries (
  id TEXT PRIMARY KEY,
  client_id TEXT NOT NULL UNIQUE,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  day_id TEXT NOT NULL REFERENCES days(id) ON DELETE CASCADE,
  content TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sync_jobs (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  payload_json TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'done', 'failed')),
  attempts INTEGER NOT NULL DEFAULT 0,
  available_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_error TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS email_verification_tokens (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  expires_at TEXT NOT NULL,
  used_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS rate_limits (
  id TEXT PRIMARY KEY,
  action TEXT NOT NULL,
  subject TEXT NOT NULL,
  window_start TEXT NOT NULL,
  count INTEGER NOT NULL DEFAULT 0,
  UNIQUE (action, subject, window_start)
);

CREATE TABLE IF NOT EXISTS comments (
  id TEXT PRIMARY KEY,
  target_type TEXT NOT NULL CHECK (target_type IN ('guide', 'journal', 'post')),
  target_id TEXT NOT NULL,
  parent_id TEXT REFERENCES comments(id) ON DELETE SET NULL,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('published', 'pending', 'hidden', 'deleted')),
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_comments_target
  ON comments(target_type, target_id, created_at);

CREATE TABLE IF NOT EXISTS comment_images (
  id TEXT PRIMARY KEY,
  comment_id TEXT NOT NULL REFERENCES comments(id) ON DELETE CASCADE,
  media_id TEXT NOT NULL REFERENCES media_assets(id) ON DELETE RESTRICT,
  sort_order INTEGER
);

CREATE TABLE IF NOT EXISTS posts (
  id TEXT PRIMARY KEY,
  author_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('markdown', 'html')),
  body_md TEXT,
  html_asset_id TEXT REFERENCES media_assets(id) ON DELETE RESTRICT,
  cover_media_id TEXT REFERENCES media_assets(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('draft', 'pending', 'published', 'rejected')),
  reject_reason TEXT,
  ai_assisted INTEGER NOT NULL DEFAULT 0 CHECK (ai_assisted IN (0, 1)),
  created_at TEXT NOT NULL,
  published_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_posts_public
  ON posts(status, published_at, created_at);

CREATE TABLE IF NOT EXISTS trip_edits (
  id TEXT PRIMARY KEY,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  action TEXT NOT NULL CHECK (action IN ('shift_dates', 'update_day', 'add_day', 'delete_day', 'set_booking', 'delete_booking')),
  summary TEXT NOT NULL,
  detail_json TEXT,
  git_commit TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_trip_edits_recent
  ON trip_edits(trip_id, created_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS booking_drafts (
  id TEXT PRIMARY KEY,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,
  fields_json TEXT NOT NULL,
  confidence_json TEXT NOT NULL,
  ocr_text TEXT NOT NULL,
  warnings_json TEXT NOT NULL DEFAULT '[]',
  media_id TEXT NOT NULL REFERENCES media_assets(id) ON DELETE RESTRICT,
  created_by TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bookings (
  id TEXT PRIMARY KEY,
  trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('hotel', 'flight', 'train', 'car', 'ticket', 'other')),
  title TEXT NOT NULL,
  start_date TEXT,
  end_date TEXT,
  fields_json TEXT NOT NULL,
  media_id TEXT REFERENCES media_assets(id) ON DELETE SET NULL,
  created_by TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bookings_trip_dates
  ON bookings(trip_id, start_date, created_at DESC);
