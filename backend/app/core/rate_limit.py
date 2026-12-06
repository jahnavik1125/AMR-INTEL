"""
AMR-INTEL — Per-IP Sliding-Window Rate Limiter for AI Endpoints

Protects public Gemini endpoints against quota abuse while staying lightweight
(pure stdlib, bounded memory, zero external Redis dependency) for Render Free tier.

Proxy IP safety behind Render / Cloudflare:
  - Never blindly trusts the left-most X-Forwarded-For entry (which clients can spoof).
  - When TRUSTED_PROXY_HOPS > 0, prefers edge-overwritten single-IP headers
    (CF-Connecting-IP / True-Client-IP) if valid, or takes the right-most untrusted
    hop from X-Forwarded-For (parts[-TRUSTED_PROXY_HOPS]), validated via ipaddress.
  - When TRUSTED_PROXY_HOPS == 0, ignores forwarding headers and uses request.client.host.
  - Caps tracked IP buckets to prevent memory exhaustion under IP-rotation floods.
"""

from __future__ import annotations

import ipaddress
import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from backend.app.core.config import get_settings


def _normalize_ip(raw: str | None) -> str | None:
    if not raw:
        return None
    candidate = raw.strip()
    if not candidate or len(candidate) > 64:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


class SlidingWindowRateLimiter:
    def __init__(self, window_seconds: int = 60, max_tracked_ips: int = 5000) -> None:
        self.window_seconds = window_seconds
        self.max_tracked_ips = max_tracked_ips
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def _prune_stale_locked(self, cutoff: float) -> None:
        stale = [k for k, dq in self._hits.items() if not dq or dq[-1] <= cutoff]
        for k in stale:
            self._hits.pop(k, None)
        # Hard cap fallback if under distributed flood within a single window
        while len(self._hits) >= self.max_tracked_ips:
            oldest_key = next(iter(self._hits))
            self._hits.pop(oldest_key, None)

    def check(self, client_key: str, max_requests: int) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        if max_requests <= 0:
            return True, 0

        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if client_key not in self._hits and len(self._hits) >= self.max_tracked_ips:
                self._prune_stale_locked(cutoff)
            q = self._hits[client_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, math.ceil(self.window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0


ai_rate_limiter = SlidingWindowRateLimiter(window_seconds=60)


def extract_client_ip(request: Request, trusted_proxy_hops: int | None = None) -> str:
    hops = (
        trusted_proxy_hops
        if trusted_proxy_hops is not None
        else get_settings().trusted_proxy_hops
    )

    if hops > 0:
        # Prefer single-IP headers overwritten by Render/Cloudflare edge proxies
        for header_name in ("cf-connecting-ip", "true-client-ip"):
            edge_ip = _normalize_ip(request.headers.get(header_name))
            if edge_ip:
                return edge_ip

        # Parse X-Forwarded-For from the RIGHT to resist client-supplied left-side spoofing
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            valid_ips = [
                ip for ip in (_normalize_ip(part) for part in forwarded.split(",")) if ip
            ]
            if valid_ips:
                idx = max(0, len(valid_ips) - hops)
                return valid_ips[idx]

    if request.client and request.client.host:
        return _normalize_ip(request.client.host) or request.client.host
    return "unknown"


async def require_ai_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing per-IP AI request limits."""
    settings = get_settings()
    limit = settings.ai_rate_limit_per_minute
    client_ip = extract_client_ip(request, trusted_proxy_hops=settings.trusted_proxy_hops)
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
