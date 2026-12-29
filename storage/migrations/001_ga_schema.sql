-- 001_ga_schema.sql
--
--   ga_properties      GA4 properties the connected Google account can see
--   ga_sessions_daily  visits per day and dimension tuple; behind every tab
--   ga_sync_state      key/value: how far each property is synced
--
-- Google's tokens are not here: core stores them encrypted.

-- ── GA properties (workspace structure) ─────────────────────────────────────

CREATE TABLE IF NOT EXISTS ga_properties (
    property_id      TEXT PRIMARY KEY,         -- numeric string, e.g. "496125730"
    account_id       TEXT NOT NULL,
    account_name     TEXT,
    property_name    TEXT,
    create_time      TIMESTAMPTZ,
    is_selected      BOOLEAN NOT NULL DEFAULT false,  -- one row at a time
    raw_data         JSONB NOT NULL DEFAULT '{}'::jsonb,
    last_synced_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ga_properties_selected
    ON ga_properties (is_selected) WHERE is_selected;


-- ── Daily session metrics (the core fact table) ────────────────────────────
-- One row per property, day, page, country, device, source and medium.

CREATE TABLE IF NOT EXISTS ga_sessions_daily (
    property_id            TEXT NOT NULL,
    date                   DATE NOT NULL,
    landing_page           TEXT NOT NULL DEFAULT '',
    country                TEXT NOT NULL DEFAULT '',
    device_category        TEXT NOT NULL DEFAULT '',
    session_source         TEXT NOT NULL DEFAULT '',
    session_medium         TEXT NOT NULL DEFAULT '',
    session_referrer       TEXT NOT NULL DEFAULT '',  -- no longer filled, see TRAFFIC in src/google_analytics_sync.py

    -- Metrics (GA4 names)
    sessions               INTEGER NOT NULL DEFAULT 0,
    engaged_sessions       INTEGER NOT NULL DEFAULT 0,
    key_events             INTEGER NOT NULL DEFAULT 0,
    total_users            INTEGER NOT NULL DEFAULT 0,
    active_users           INTEGER NOT NULL DEFAULT 0,
    average_session_duration NUMERIC(12, 4) NOT NULL DEFAULT 0,
    bounce_rate            NUMERIC(8, 4) NOT NULL DEFAULT 0,

    -- Computed at sync time so dashboard SQL stays simple
    is_llm_referrer        BOOLEAN NOT NULL DEFAULT false,
    llm_referrer_label     TEXT NOT NULL DEFAULT '',  -- 'ChatGPT' | 'Gemini' | 'Perplexity AI' | ''

    last_synced_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (property_id, date, landing_page, country, device_category, session_source, session_medium, session_referrer)
);

CREATE INDEX IF NOT EXISTS idx_ga_sessions_daily_date
    ON ga_sessions_daily (property_id, date DESC);
CREATE INDEX IF NOT EXISTS idx_ga_sessions_daily_llm
    ON ga_sessions_daily (property_id, is_llm_referrer, date DESC) WHERE is_llm_referrer;


-- ── Sync state (kv) ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS ga_sync_state (
    key         TEXT PRIMARY KEY,
    value       JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
