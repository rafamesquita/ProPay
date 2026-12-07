from hashlib import sha256

import pytest
from fastapi.testclient import TestClient

from app.http import auth
from app.main import app


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/appointments"),
    ("GET", "/appointments/history"),
    ("POST", "/appointments"),
    ("PUT", "/appointments/12345678-1234-1234-1234-123456789012"),
    ("DELETE", "/appointments/12345678-1234-1234-1234-123456789012"),
])
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic wrong"}])
def test_token_required_for_all_appointment_operations(auth_headers, method, path, headers):
    with TestClient(app) as client:
        response = client.request(method, path, headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("content", [None, "invalid digest"])
def test_missing_or_invalid_hash_keeps_agenda_closed(monkeypatch, tmp_path, content):
    digest_file = tmp_path / "bookflow_token.sha256"
    if content is not None:
        digest_file.write_text(content, encoding="ascii")
    monkeypatch.setattr(auth, "token_hash_file", digest_file)
    with TestClient(app) as client:
        assert client.get("/appointments").status_code == 503


@pytest.mark.integration
def test_rotating_hash_revokes_previous_token(db, monkeypatch, auth_headers):
    monkeypatch.setattr("app.infrastructure.database.engine", db)
    with TestClient(app) as client:
        initial = client.get("/appointments", headers=auth_headers)
        assert initial.status_code == 200
        assert initial.headers["Cache-Control"] == "no-store"
        replacement = "different-synthetic-token"
        auth.token_hash_file.write_text(sha256(replacement.encode()).hexdigest(), encoding="ascii")
        assert client.get("/appointments", headers=auth_headers).status_code == 401
        assert client.get("/appointments", headers={"Authorization": f"Bearer {replacement}"}).status_code == 200
