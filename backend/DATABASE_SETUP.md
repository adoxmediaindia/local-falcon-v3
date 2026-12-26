# LOCAL FALCON V3 — Local PostgreSQL + PostGIS Setup

## Why Docker PostGIS (Port `5433`)

Host inspection found:
- Local Windows service `postgresql-x64-18` is **running on port `5432`**.
- **PostGIS is not installed** in `C:\Program Files\PostgreSQL\18\share\extension\`.
- **Docker Desktop is installed**, so `docker-compose.yml` provisions an isolated official `postgis/postgis:17-3.5` container on **`127.0.0.1:5433`** with a persistent named volume (`local_falcon_v3_pgdata`).

Your existing PostgreSQL 18 installation and any databases inside it remain completely untouched.

---

## Setup Steps

### 1. Start Docker Desktop

Launch **Docker Desktop** from the Start menu and wait until it reports **Engine running**.

Verify from the repo root:
```powershell
docker info --format "{{.ServerVersion}}"
```

### 2. Create `backend/.env` (Git-ignored)

Copy `backend/.env.example` to `backend/.env` and generate a local development password (do **not** commit `backend/.env` or reuse production passwords):

```powershell
Copy-Item backend/.env.example backend/.env
```

Set matching values inside `backend/.env`:
```env
POSTGRES_DB="local_falcon_v3"
POSTGRES_USER="local_falcon_dev"
POSTGRES_PASSWORD="<your-local-dev-password>"
POSTGRES_PORT=5433

DATABASE_URL="postgresql+psycopg://local_falcon_dev:<your-local-dev-password>@127.0.0.1:5433/local_falcon_v3"
POSTGIS_REQUIRED=true
POSTGIS_SRID=4326
```

### 3. Start the PostGIS container

From the repository root:
```powershell
docker compose --env-file backend/.env up -d postgres
docker compose --env-file backend/.env ps
```

`backend/docker/init/01-enable-postgis.sql` automatically runs `CREATE EXTENSION IF NOT EXISTS postgis;` on first initialization.

### 4. Verify SQLAlchemy & PostGIS connectivity

From `backend/`:
```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

In another terminal:
```powershell
curl.exe -i http://127.0.0.1:8000/api/v1/health
curl.exe -i http://127.0.0.1:8000/api/v1/health/db
```

Both endpoints should return **HTTP `200 OK`** with:
- `"status": "ok"`
- `"database": { "status": "connected", "postgis_status": "available", ... }`

### Stopping the container (data preserved)

```powershell
docker compose --env-file backend/.env stop postgres
```

*(Never run `docker compose down -v` unless you intentionally want to destroy the named local dev volume.)*
