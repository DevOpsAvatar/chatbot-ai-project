"""Create the schema and the app's limited database role. Runs as a Job with the admin login.

The app itself connects as ada_app, which can read and write rows but cannot create,
alter or drop anything. Safe to run repeatedly.
"""
import os
import pathlib
import sys

import psycopg
from psycopg import sql

ROLE = "ada_app"


def main() -> int:
    app_password = os.environ["APP_DB_PASSWORD"]
    with psycopg.connect(
        host=os.environ["DB_HOST"],
        port=int(os.getenv("DB_PORT", "5432")),
        user=os.environ["MIGRATE_DB_USER"],
        password=os.environ["MIGRATE_DB_PASSWORD"],
        dbname=os.getenv("DB_NAME", "chatbot"),
        sslmode=os.getenv("DB_SSLMODE", "require"),
        connect_timeout=10,
        autocommit=True,
    ) as conn:
        conn.execute((pathlib.Path(__file__).parent / "schema.sql").read_text())
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (ROLE,)).fetchone()
        verb = "ALTER" if exists else "CREATE"
        conn.execute(
            sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(
                sql.SQL(verb), sql.Identifier(ROLE), sql.Literal(app_password)
            )
        )
        conn.execute(sql.SQL("GRANT SELECT, INSERT ON users TO {}").format(sql.Identifier(ROLE)))
        conn.execute(sql.SQL("GRANT SELECT, INSERT, DELETE ON messages TO {}").format(sql.Identifier(ROLE)))
        conn.execute(
            sql.SQL("GRANT USAGE ON SEQUENCE users_id_seq, messages_id_seq TO {}").format(sql.Identifier(ROLE))
        )
    print("migration complete; role", ROLE, "has row access only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
