from fastapi.testclient import TestClient

from app.http.body_limit import MAX_BODY_BYTES
from app.main import app


def test_oversized_body_is_rejected_before_parsing():
    with TestClient(app) as client:
        response = client.post("/appointments", content=b"!" * (MAX_BODY_BYTES + 1))
    assert response.status_code == 413
    assert response.json()["code"] == "PAYLOAD_TOO_LARGE"


def test_oversized_stream_is_rejected_without_content_length():
    def stream():
        yield b"!" * MAX_BODY_BYTES
        yield b"!"

    with TestClient(app) as client:
        response = client.put(
            "/appointments/12345678-1234-1234-1234-123456789012", content=stream(),
        )
    assert response.status_code == 413
    assert response.json()["code"] == "PAYLOAD_TOO_LARGE"
