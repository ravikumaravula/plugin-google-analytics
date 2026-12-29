-- 001_ga_schema_down.sql
--
-- ga_landing_pages_daily and ga_oauth_state were created before v0.2.2.

DROP TABLE IF EXISTS ga_sync_state;
DROP TABLE IF EXISTS ga_landing_pages_daily;
DROP TABLE IF EXISTS ga_sessions_daily;
DROP TABLE IF EXISTS ga_oauth_state;
DROP TABLE IF EXISTS ga_properties;
