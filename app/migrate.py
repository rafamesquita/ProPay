from pathlib import Path

from sqlalchemy import Engine, text

from app.infrastructure.database import engine

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def migrate(target: Engine) -> None:
    with target.begin() as connection:
        connection.execute(text("SELECT pg_advisory_xact_lock(256428104)"))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS bookflow_schema_migrations (
                version text PRIMARY KEY
            )
        """))
        applied = set(connection.execute(text(
            "SELECT version FROM bookflow_schema_migrations"
        )).scalars())
        for migration in sorted(MIGRATIONS.glob("[0-9]*.sql")):
            if migration.name in applied:
                continue
            connection.exec_driver_sql(migration.read_text(encoding="utf-8"))
            connection.execute(text(
                "INSERT INTO bookflow_schema_migrations (version) VALUES (:version)"
            ), {"version": migration.name})


if __name__ == "__main__":
    migrate(engine)
