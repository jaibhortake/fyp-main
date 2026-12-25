"""Minimal in-process sliding-window rate limiter for brute-force protection.

DroneVault's authentication endpoints had no limit on failed login attempts,
which is the single most common "industry readiness" gap in self-hosted
dashboards (see OWASP ASVS 2.2.1 — credential-stuffing / brute-force
resistance). This module adds one with no new dependency.

It is intentionally in-memory: DroneVault is a self-hosted, typically
single-process deployment (see docs/DEPLOYMENT.md), so a per-process limiter
is sufficient and avoids pulling in Redis purely for this. If DroneVault is
ever run with multiple worker processes behind a load balancer, this should
be swapped for a shared store (e.g. Redis) — noted in docs/DEPLOYMENT.md.
"""

import time
from collections import defaultdict, deque
from threading import Lock


class SlidingWindowLimiter:
    def __init__(self, max_attempts: int, window_seconds: int):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = Lock()

    def _prune(self, key: str, now: float) -> None:
        q = self._hits[key]
        while q and now - q[0] > self.window_seconds:
            q.popleft()

    def is_blocked(self, key: str) -> bool:
        """Check without recording an attempt."""
        with self._lock:
            now = time.monotonic()
            self._prune(key, now)
            return len(self._hits[key]) >= self.max_attempts

    def hit(self, key: str) -> int:
        """Record an attempt and return how many are now in the window."""
        with self._lock:
            now = time.monotonic()
            self._prune(key, now)
            self._hits[key].append(now)
            return len(self._hits[key])

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def retry_after_seconds(self, key: str) -> int:
        with self._lock:
            q = self._hits.get(key)
            if not q:
                return 0
            now = time.monotonic()
            self._prune(key, now)
            if not q:
                return 0
            return max(0, int(self.window_seconds - (now - q[0])))


# 5 failed logins per username+IP per 5 minutes, then a 429 until the window clears.
login_limiter = SlidingWindowLimiter(max_attempts=5, window_seconds=300)
