from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.http import rate_limit


def make_app(ip_burst: int, global_burst: int, *, trusted_proxy_ip: str | None = None) -> FastAPI:
    app = FastAPI()
    app.add_middleware(
        rate_limit.RateLimitMiddleware,
        ip_rate=2, ip_burst=ip_burst, global_rate=10, global_burst=global_burst,
        trusted_proxy_ip=trusted_proxy_ip,
    )

    @app.get("/probe")
    def probe():
        return {"ok": True}

    return app


def test_limits_peer_and_refills_after_wait(monkeypatch):
    now = 0.0
    monkeypatch.setattr(rate_limit, "monotonic", lambda: now)
    with TestClient(make_app(ip_burst=2, global_burst=10)) as client:
        assert client.get("/probe").status_code == 200
        assert client.get("/probe").status_code == 200
        response = client.get("/probe", headers={"X-Forwarded-For": "198.51.100.4"})
        assert response.status_code == 429
        assert response.json()["code"] == "RATE_LIMITED"
        assert response.headers["Retry-After"] == "1"
        now += 0.5
        assert client.get("/probe").status_code == 200


def test_global_limit_applies_across_different_peers(monkeypatch):
    monkeypatch.setattr(rate_limit, "monotonic", lambda: 0.0)
    app = make_app(ip_burst=2, global_burst=2)
    for index, expected in enumerate((200, 200, 429), start=1):
        with TestClient(app, client=(f"198.51.100.{index}", 50000)) as client:
            assert client.get("/probe").status_code == expected


def test_rejected_peer_cannot_consume_global_quota(monkeypatch):
    monkeypatch.setattr(rate_limit, "monotonic", lambda: 0.0)
    app = make_app(ip_burst=1, global_burst=2)
    with TestClient(app, client=("198.51.100.1", 50000)) as noisy:
        assert noisy.get("/probe").status_code == 200
        assert noisy.get("/probe").status_code == 429
    with TestClient(app, client=("198.51.100.2", 50000)) as another:
        assert another.get("/probe").status_code == 200


def test_trusted_proxy_uses_only_global_quota(monkeypatch):
    monkeypatch.setattr(rate_limit, "monotonic", lambda: 0.0)
    proxy_ip = "198.51.100.1"
    app = make_app(ip_burst=1, global_burst=3, trusted_proxy_ip=proxy_ip)

    with TestClient(app, client=("198.51.100.2", 50000)) as direct:
        assert direct.get("/probe").status_code == 200
        assert direct.get("/probe", headers={"X-Forwarded-For": proxy_ip}).status_code == 429

    with TestClient(app, client=(proxy_ip, 50000)) as proxy:
        assert proxy.get("/probe").status_code == 200
        assert proxy.get("/probe").status_code == 200
        assert proxy.get("/probe").status_code == 429
