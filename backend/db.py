"""Database connections and transactional, ordered PostgreSQL migrations."""

import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=10)


def init_db():
    migrations = Path(__file__).with_name("migrations")
    with connect() as db:
        # API and worker may start simultaneously.
        db.execute("SELECT pg_advisory_xact_lock(824527704)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                name text PRIMARY KEY,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
        """)
        applied = {row["name"] for row in db.execute("SELECT name FROM schema_migrations")}
        for script in sorted(migrations.glob("*.sql")):
            if script.name in applied:
                continue
            db.execute(script.read_text(encoding="utf-8-sig"))
            db.execute("INSERT INTO schema_migrations(name) VALUES (%s)", (script.name,))
