"""Production TTL cache abstraction with Redis (redis-py) and in-memory fallback.

Security & reliability invariants:
- Uses strictly JSON serialization (never pickle) to prevent deserialization attacks.
- Shared provider cache MUST NOT store private user-scoped data across users.
- Handles Redis outages gracefully by falling back to a bounded in-memory TTL cache
  without breaking user requests or fabricating healthy Redis status.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)

_SHARED_KEY_PREFIX = "lfv3:cache:"
_DISALLOWED_PRIVATE_MARKERS = ("user:", "session:", "token:", "lead:", "auth:")


def _assert_public_cache_key(key: str) -> None:
    lower = key.strip().lower()
    if not lower:
        raise ValueError("Cache key must not be empty.")
    for marker in _DISALLOWED_PRIVATE_MARKERS:
        if lower.startswith(marker) or f":{marker}" in lower:
            raise ValueError(
                f"Refusing to store private key '{key}' in shared provider cache."
            )


class InMemoryTTLCache:
    """Thread-safe bounded TTL cache used for local dev and Redis fallback."""

    def __init__(self, max_entries: int = 512) -> None:
        self._lock = threading.Lock()
        self._store: dict[str, tuple[float, str]] = {}
        self._max_entries = max_entries

    def get(self, key: str) -> Any | None:
        _assert_public_cache_key(key)
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, raw_json = entry
            if expires_at <= now:
                self._store.pop(key, None)
                return None
        try:
            return json.loads(raw_json)
        except ValueError:
            return None

    def set(self, key: str, value: Any, ttl_seconds: int = 300) -> None:
        _assert_public_cache_key(key)
        raw_json = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
        expires_at = time.monotonic() + max(1, int(ttl_seconds))
        with self._lock:
            if len(self._store) >= self._max_entries:
                oldest_key = min(self._store, key=lambda k: self._store[k][0])
                self._store.pop(oldest_key, None)
            self._store[key] = (expires_at, raw_json)

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._store)


class RedisOrMemoryCache:
    """Redis-backed JSON TTL cache with automatic graceful fallback to memory."""

    def __init__(
        self,
        *,
        redis_url: str | None = None,
        client_override: Any | None = None,
        connect_timeout_seconds: float = 2.0,
        max_memory_entries: int = 512,
    ) -> None:
        self._redis_url = (redis_url or "").strip() or None
        self._connect_timeout = connect_timeout_seconds
        self._memory = InMemoryTTLCache(max_entries=max_memory_entries)
        self._client: Any | None = client_override
        self._lock = threading.Lock()
        self._initialized = client_override is not None

    def configure(self, redis_url: str | None, *, client_override: Any | None = None) -> None:
        with self._lock:
            self._redis_url = (redis_url or "").strip() or None
            self._client = client_override
            self._initialized = client_override is not None

    @property
    def is_redis_configured(self) -> bool:
        return self._redis_url is not None or self._client is not None

    def _get_redis_client(self) -> Any | None:
        if self._initialized:
            return self._client
        with self._lock:
            if self._initialized:
                return self._client
            self._initialized = True
            if not self._redis_url:
                return None
            try:
                import redis  # type: ignore[import-untyped]

                self._client = redis.Redis.from_url(
                    self._redis_url,
                    decode_responses=True,
                    socket_connect_timeout=self._connect_timeout,
                    socket_timeout=self._connect_timeout,
                    retry_on_timeout=False,
                )
            except Exception as exc:  # pragma: no cover - defensive import/URL guard
                logger.warning("Failed to initialize Redis client: %s", type(exc).__name__)
                self._client = None
            return self._client

    def _namespaced(self, key: str) -> str:
        return f"{_SHARED_KEY_PREFIX}{key}"

    def get(self, key: str) -> Any | None:
        _assert_public_cache_key(key)
        client = self._get_redis_client()
        if client is not None:
            try:
                raw = client.get(self._namespaced(key))
                if raw is not None:
                    return json.loads(raw)
                return None
            except Exception as exc:
                logger.warning(
                    "Redis GET failed (%s); falling back to memory cache.",
                    type(exc).__name__,
                )
        return self._memory.get(key)

    def set(self, key: str, value: Any, ttl_seconds: int = 300) -> None:
        _assert_public_cache_key(key)
        ttl = max(1, int(ttl_seconds))
        raw_json = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
        client = self._get_redis_client()
        if client is not None:
            try:
                client.setex(self._namespaced(key), ttl, raw_json)
                return
            except Exception as exc:
                logger.warning(
                    "Redis SETEX failed (%s); storing in memory fallback.",
                    type(exc).__name__,
                )
        self._memory.set(key, json.loads(raw_json), ttl_seconds=ttl)

    def delete(self, key: str) -> None:
        client = self._get_redis_client()
        if client is not None:
            try:
                client.delete(self._namespaced(key))
            except Exception as exc:
                logger.warning("Redis DELETE failed: %s", type(exc).__name__)
        self._memory.delete(key)

    def clear(self) -> None:
        self._memory.clear()

    def health(self) -> dict[str, Any]:
        """Return live cache readiness without ever fabricating Redis connectivity."""
        client = self._get_redis_client()
        if client is None:
            return {
                "configured": False,
                "backend": "memory",
                "status": "fallback_memory",
                "connected": False,
                "memory_entries": self._memory.size(),
                "latency_ms": None,
                "error": None,
            }

        started = time.perf_counter()
        try:
            ok = bool(client.ping())
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return {
                "configured": True,
                "backend": "redis" if ok else "memory",
                "status": "connected" if ok else "unreachable",
                "connected": ok,
                "memory_entries": self._memory.size(),
                "latency_ms": latency_ms,
                "error": None if ok else "Redis ping returned false.",
            }
        except Exception as exc:
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return {
                "configured": True,
                "backend": "memory",
                "status": "degraded_fallback",
                "connected": False,
                "memory_entries": self._memory.size(),
                "latency_ms": latency_ms,
                "error": f"Redis unreachable ({type(exc).__name__}); using memory fallback.",
            }


def _build_default_cache() -> RedisOrMemoryCache:
    from app.core.config import get_settings

    settings = get_settings()
    return RedisOrMemoryCache(redis_url=settings.REDIS_URL)


provider_cache = _build_default_cache()
