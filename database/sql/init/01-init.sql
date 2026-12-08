-- Runs once, when the PostgreSQL data volume is first created.
-- Schema objects themselves are created by Alembic migrations, not here.

CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS citext;

-- Separate database used by the automated test suite.
SELECT 'CREATE DATABASE gtf_test'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'gtf_test')\gexec

\connect gtf_test
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS citext;
