"""Thread-safe in-memory sliding-window rate limiter for login protection.

Note: Suitable for single-worker local/staging deployments. For horizontal
multi-worker production deployments, replace with a shared Redis-backed store.
"""

from __future__ import annotations

from collections import deque
import math
import threading
import time


class SlidingWindowRateLimiter:
    """Tracks timestamps per key within a sliding window."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check_and_record(
        self,
        key: str,
        *,
        max_attempts: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """Record an attempt if allowed. Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_attempts:
                retry_after = max(1, math.ceil(window_seconds - (now - bucket[0])))
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset_key(self, key: str) -> None:
        """Clear recorded attempts for a key (e.g. after successful login)."""
        with self._lock:
            self._buckets.pop(key, None)

    def clear(self) -> None:
        """Clear all buckets (primarily for test isolation)."""
        with self._lock:
            self._buckets.clear()


login_rate_limiter = SlidingWindowRateLimiter()
