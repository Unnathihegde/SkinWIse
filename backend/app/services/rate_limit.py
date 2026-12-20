"""Small in-memory sliding-window rate limiter.

This is per-process only. Production deployments with multiple workers must use
a shared store such as Redis.
"""

from __future__ import annotations

import threading
import time
from collections import deque


class InMemoryRateLimiter:
    def __init__(self, max_requests: int = 10, window_seconds: float = 60.0) -> None:
        if max_requests < 1 or window_seconds <= 0:
            raise ValueError("max_requests and window_seconds must be positive")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, float]:
        """Record a request if allowed.

        Returns (allowed, retry_after_seconds). Denied requests are not recorded.
        """
        now = time.monotonic()
        with self._lock:
            events = self._events.setdefault(key, deque())
            cutoff = now - self.window_seconds
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= self.max_requests:
                retry_after = max(0.0, events[0] + self.window_seconds - now)
                return False, retry_after
            events.append(now)
            return True, 0.0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
