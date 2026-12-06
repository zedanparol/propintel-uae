-- Runs once, when the propintel-pgdata volume is first initialised.
-- Alembic also creates these (IF NOT EXISTS), so managed databases get them too.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
