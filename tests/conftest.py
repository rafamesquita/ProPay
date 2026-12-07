import os
from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://unused:unused@127.0.0.1/unused")
# Business tests share an app instance. Limiter behavior is tested with its own app.
os.environ["BOOKFLOW_IP_BURST"] = "10000"
os.environ["BOOKFLOW_GLOBAL_BURST"] = "10000"


@pytest.fixture
def auth_headers(monkeypatch, tmp_path):
    from app.http import auth

    token = token_urlsafe(32)
    digest_file = tmp_path / "bookflow_token.sha256"
    digest_file.write_text(sha256(token.encode()).hexdigest(), encoding="ascii")
    monkeypatch.setattr(auth, "token_hash_file", digest_file)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def integration_engine():
    from app.migrate import migrate

    value = os.environ.get("TEST_DATABASE_URL")
    if not value:
        pytest.fail("Configure TEST_DATABASE_URL com um PostgreSQL de teste descartável.")
    url = make_url(value)
    if url.drivername != "postgresql+psycopg" or url.database != "bookflow_test":
        pytest.fail("TEST_DATABASE_URL deve usar postgresql+psycopg e o banco bookflow_test.")

    name = f"bookflow_test_{uuid4().hex}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        target = create_engine(url.set(database=name), pool_pre_ping=True)
        try:
            migrate(target)
            migrate(target)
            yield target
        finally:
            target.dispose()
            with admin.connect() as connection:
                connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    finally:
        admin.dispose()


@pytest.fixture
def db(integration_engine):
    with integration_engine.begin() as connection:
        connection.execute(text("TRUNCATE appointment_history, appointments"))
    return integration_engine
