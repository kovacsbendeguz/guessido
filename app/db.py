from __future__ import annotations

import time
from pathlib import Path

import psycopg
from flask import current_app, g, request
from psycopg.rows import dict_row

from app.config import MIGRATIONS_DIR


def connect(database_url: str | None = None):
    url = database_url or current_app.config["DATABASE_URL"]
    if not url:
        raise RuntimeError("DATABASE_URL is required.")
    return psycopg.connect(url, autocommit=True, row_factory=dict_row)


def register_database(app) -> None:
    @app.before_request
    def open_database():
        if request.endpoint not in {"static"}:
            g.db = connect()

    @app.teardown_request
    def close_database(_error):
        db = g.pop("db", None)
        if db is not None:
            db.close()


def run_migrations(database_url: str | None = None, migrations_dir: Path = MIGRATIONS_DIR) -> list[str]:
    applied_now: list[str] = []
    last_error = None

    for _ in range(30):
        try:
            with connect(database_url) as db:
                with db.transaction():
                    db.execute("SELECT pg_advisory_xact_lock(hashtext('wedding-platform-migrations'))")
                    db.execute(
                        """
                        CREATE TABLE IF NOT EXISTS schema_migrations (
                            version TEXT PRIMARY KEY,
                            applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                        )
                        """
                    )
                    already = {
                        row["version"]
                        for row in db.execute("SELECT version FROM schema_migrations").fetchall()
                    }
                    for sql_file in sorted(migrations_dir.glob("*.sql")):
                        version = sql_file.name
                        if version in already:
                            continue
                        sql = sql_file.read_text(encoding="utf-8")
                        db.execute(sql)
                        db.execute(
                            "INSERT INTO schema_migrations (version) VALUES (%s)",
                            (version,),
                        )
                        applied_now.append(version)
            return applied_now
        except psycopg.OperationalError as exc:
            last_error = exc
            time.sleep(1)

    raise RuntimeError("Could not connect to PostgreSQL to run migrations.") from last_error
