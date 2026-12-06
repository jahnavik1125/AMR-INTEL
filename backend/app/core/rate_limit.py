"""
AMR-INTEL — Per-IP Sliding-Window Rate Limiter for AI Endpoints

Protects public Gemini endpoints against quota abuse while staying lightweight
(pure stdlib, zero external Redis dependency) for student/free-tier cloud hosting.
Returns standard HTTP 429 Too Many Requests with Retry-After headers.
"""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from backend.app.core.config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def check(self, client_key: str, max_requests: int) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        if max_requests <= 0:
            return True, 0

        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[client_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, math.ceil(self.window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0


ai_rate_limiter = SlidingWindowRateLimiter(window_seconds=60)


def extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


async def require_ai_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing per-IP AI request limits."""
    settings = get_settings()
    limit = settings.ai_rate_limit_per_minute
    client_ip = extract_client_ip(request)
    allowed, retry_after = ai_rate_limiter.check(client_ip, limit)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"AI rate limit exceeded ({limit} requests/minute per IP). "
                f"Please retry after {retry_after} seconds."
            ),
            headers={"Retry-After": str(retry_after)},
        )
