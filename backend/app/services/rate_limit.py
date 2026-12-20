"""Small in-memory sliding-window rate limiter.

This is per-process only. Production deployments with multiple workers must use
a shared store such as Redis.
"""

from __future__ import annotations

import threading
import time
from collections import deque


class InMemoryRateLimiter:
    def __init__(
        self,
        max_requests: int = 10,
        window_seconds: float = 60.0,
        prune_threshold: int = 1024,
    ) -> None:
        if max_requests < 1 or window_seconds <= 0:
            raise ValueError("max_requests and window_seconds must be positive")
        if prune_threshold < 1:
            raise ValueError("prune_threshold must be positive")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.prune_threshold = prune_threshold
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    @property
    def tracked_keys(self) -> int:
        """Number of client keys currently held in memory (for tests/metrics)."""
        with self._lock:
            return len(self._events)

    def _prune_stale_keys(self, now: float) -> None:
        """Drop keys whose entire window has expired.

        Without this, a long-running process would retain one empty deque per
        client address forever. Called under ``self._lock``.
        """
        cutoff = now - self.window_seconds
        stale = [key for key, events in self._events.items() if not events or events[-1] <= cutoff]
        for key in stale:
            del self._events[key]

    def check(self, key: str) -> tuple[bool, float]:
        """Record a request if allowed.

        Returns (allowed, retry_after_seconds). Denied requests are not recorded.
        """
        now = time.monotonic()
        with self._lock:
            if len(self._events) >= self.prune_threshold:
                self._prune_stale_keys(now)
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
