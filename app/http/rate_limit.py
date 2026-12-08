from collections import OrderedDict
from dataclasses import dataclass
from math import ceil
from threading import Lock
from time import monotonic

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


@dataclass
class Bucket:
    tokens: float
    updated_at: float

    def refill(self, now: float, rate: int, burst: int) -> None:
        self.tokens = min(burst, self.tokens + (now - self.updated_at) * rate)
        self.updated_at = now


class RateLimitMiddleware:
    def __init__(
        self, app: ASGIApp, *, ip_rate: int, ip_burst: int, global_rate: int, global_burst: int,
        trusted_proxy_ip: str | None = None,
    ) -> None:
        self.app = app
        self.ip_rate = ip_rate
        self.ip_burst = ip_burst
        self.global_rate = global_rate
        self.global_burst = global_burst
        self.trusted_proxy_ip = trusted_proxy_ip
        self.global_bucket = Bucket(global_burst, monotonic())
        self.clients: OrderedDict[str, Bucket] = OrderedDict()
        self.lock = Lock()

    def retry_after(self, ip: str) -> int | None:
        with self.lock:
            now = monotonic()
            self.global_bucket.refill(now, self.global_rate, self.global_burst)
            if self.global_bucket.tokens < 1:
                return ceil((1 - self.global_bucket.tokens) / self.global_rate)

            if ip == self.trusted_proxy_ip:
                self.global_bucket.tokens -= 1
                return None

            bucket = self.clients.get(ip)
            if bucket is None:
                if len(self.clients) >= 4096:
                    self.clients.popitem(last=False)
                bucket = Bucket(self.ip_burst, now)
                self.clients[ip] = bucket
            else:
                self.clients.move_to_end(ip)
                bucket.refill(now, self.ip_rate, self.ip_burst)

            if bucket.tokens < 1:
                return ceil((1 - bucket.tokens) / self.ip_rate)
            bucket.tokens -= 1
            self.global_bucket.tokens -= 1
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            client = scope.get("client")
            wait = self.retry_after(client[0] if client else "")
            if wait is not None:
                response = JSONResponse(
                    status_code=429,
                    content={
                        "code": "RATE_LIMITED",
                        "message": "Muitas requisições. Tente novamente em instantes.",
                        "fields": [],
                    },
                    headers={"Retry-After": str(wait), "Cache-Control": "no-store"},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
