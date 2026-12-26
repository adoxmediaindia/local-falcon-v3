"""Celery application configured for Redis / Upstash TLS (JSON-only serialization).

Compatible with:
- Local development Redis (`redis://127.0.0.1:6380/0`)
- Self-hosted VPS Docker Compose Redis (`redis://redis:6379/0`)
- Upstash Free/Paid TLS Redis (`rediss://...`) with reduced polling chatter
"""

from __future__ import annotations

import ssl

from celery import Celery

from app.core.config import get_settings


def build_broker_ssl_options(redis_url: str | None) -> dict[str, object] | None:
    if not redis_url or not redis_url.strip().lower().startswith("rediss://"):
        return None
    return {"ssl_cert_reqs": ssl.CERT_REQUIRED}


def build_transport_options(redis_url: str | None) -> dict[str, object]:
    opts: dict[str, object] = {"visibility_timeout": 3600}
    if redis_url and redis_url.strip().lower().startswith("rediss://"):
        # Reduce idle command chatter on metered serverless Redis (e.g., Upstash).
        opts["heartbeat"] = 120
    return opts


def create_celery_app() -> Celery:
    settings = get_settings()
    redis_url = (settings.REDIS_URL or "").strip() or None
    broker_url = redis_url or "memory://"
    is_tls = bool(redis_url and redis_url.lower().startswith("rediss://"))
    # Avoid burning metered Upstash commands on polling result backend if TLS serverless
    backend_url = None if is_tls else (redis_url or "cache+memory://")

    celery_app = Celery(
        "local_falcon_v3",
        broker=broker_url,
        backend=backend_url,
        include=["app.worker.tasks"],
    )
    ssl_opts = build_broker_ssl_options(redis_url)
    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=180,
        task_time_limit=240,
        broker_connection_retry_on_startup=False,
        broker_transport_options=build_transport_options(redis_url),
        broker_use_ssl=ssl_opts,
        redis_backend_use_ssl=ssl_opts if backend_url and backend_url.startswith("rediss://") else None,
    )
    return celery_app


celery_app = create_celery_app()
