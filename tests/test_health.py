import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.infrastructure import database
from app.main import app

client = TestClient(app)


@pytest.mark.integration
def test_health_returns_ok_when_database_is_available(monkeypatch, db):
    monkeypatch.setattr(database, "engine", db)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_health_returns_503_without_internal_details_when_database_is_down(monkeypatch):
    def failing_ping() -> None:
        raise OperationalError("SELECT 1", {}, Exception("secret connection detail"))

    monkeypatch.setattr(database, "ping", failing_ping)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
    assert "secret" not in response.text
