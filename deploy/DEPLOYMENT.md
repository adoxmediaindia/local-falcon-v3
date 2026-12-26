# LOCAL FALCON V3 — Production Deployment Guide (Cloudflare + VPS)

## Prerequisites Required Before Deployment

1. **VPS Access**: SSH credentials and confirmation that ports `8000` and `3000` are unused (do not overwrite unrelated apps).
2. **Domain & Cloudflare**: DNS A/AAAA record pointed at VPS with **Full (Strict)** SSL and Origin Certificate installed at `/etc/ssl/cloudflare/`.
3. **Production Environment Secrets**:
   - `backend/.env.prod`:
     - `APP_ENV=production`
     - `COOKIE_SECURE=true`
     - `COOKIE_SAMESITE=lax`
     - `LOG_FORMAT=json`
     - `JWT_SECRET_KEY=<64-char random hex>`
     - `DATABASE_URL=postgresql+psycopg://local_falcon_prod:<URL_ENCODED_PASSWORD>@postgis:5432/local_falcon_v3`
     - `CORS_ORIGINS=https://app.example.com`
     - Optional: `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` (only if DataForSEO subscription is approved)
   - Root `.env.prod`:
     - `POSTGRES_DB=local_falcon_v3`
     - `POSTGRES_USER=local_falcon_prod`
     - `POSTGRES_PASSWORD=<strong random password>`
     - `NEXT_PUBLIC_API_BASE_URL=https://app.example.com/api`
     - `NEXT_PUBLIC_MAP_STYLE_URL=https://tiles.openfreemap.org/styles/positron`

## Safe Deployment Steps

```bash
# 1. Start database & Redis
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d postgis redis

# 2. Build and start backend, Celery worker, and frontend
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build backend worker frontend

# 3. Apply Alembic migrations safely (never run destructive downgrade on prod)
docker exec local-falcon-v3-prod-api alembic upgrade head

# 4. Verify health checks
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8000/api/v1/health/db
curl -fsS http://127.0.0.1:8000/api/v1/health/cache
curl -fsS http://127.0.0.1:3000/login | head -n 5
```

## Backups & Restore

Schedule `backend/scripts/backup_db.sh` via cron (daily at 02:00 UTC) and replicate dumps off-host:

```cron
0 2 * * * /opt/local-falcon-v3/backend/scripts/backup_db.sh >> /var/log/lfv3-backup.log 2>&1
```

To restore a custom-format backup into a clean target database:

```bash
docker exec -i local-falcon-v3-prod-postgis \
  pg_restore -U local_falcon_prod -d local_falcon_v3 --clean --if-exists < backups/local_falcon_v3_YYYYMMDDTHHMMSSZ.dump
```

## Recommended Minimum VPS Sizing

- **CPU**: 2 vCPU (4 vCPU recommended when running concurrent Celery website checks)
- **RAM**: 4 GB (PostGIS + Redis + FastAPI 2 workers + Celery + Next.js standalone)
- **Storage**: 40 GB SSD (with automated off-host backup retention)
- **Templates**: Copy `.env.prod.example` → `.env.prod` and `backend/.env.prod.example` → `backend/.env.prod`.

## Promoting First Admin Account

Public registration strictly assigns `role='member'`. To promote the initial owner account on the VPS:

```sql
UPDATE users SET role = 'admin' WHERE email = 'owner@your-domain.com';
```

## Known Security & Integration Notes

- Redis is wired via `redis-py` in `backend/app/core/cache.py` (JSON-only serialization, zero `pickle`, automatic in-memory TTL fallback if Redis is unreachable) and Celery (`backend/app/worker/`).
- Hindi PDF reports use bundled SIL OFL 1.1 **Noto Sans Devanagari** fonts (`backend/app/assets/fonts/`) with **HarfBuzz** (`uharfbuzz`) vector shaping for accurate Devanagari matras and conjuncts.
- External DataForSEO demand metrics remain intentionally empty unless paid credentials (`DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD`) are supplied.
- Official Survey of India / DataMeet administrative GeoJSON boundaries must be imported using `backend/scripts/import_admin_boundaries.py` (see `backend/docs/GIS_DATA_SOURCES.md`).
