# ANKA API + PostGIS: local container setup

This setup provides a repeatable **local development environment** for the FastAPI backend and PostGIS. It is not a production deployment recipe.

## Requirements

- Docker Engine
- Docker Compose v2

## Start

From the repository root:

```bash
docker compose up --build
```

Compose starts PostGIS, waits for its health check, applies every SQL migration in
`database/migrations/` in filename order, then starts the API. The API is marked
healthy only when its `/ready` endpoint can reach the configured database.

- API health: http://127.0.0.1:8000/health
- API readiness: http://127.0.0.1:8000/ready
- OpenAPI: http://127.0.0.1:8000/docs
- PostGIS: 127.0.0.1:5432

The default database password is deliberately labelled for local development only.
To override it, set `POSTGRES_PASSWORD` in the shell before starting Compose:

```bash
export POSTGRES_PASSWORD='use-a-local-development-password'
docker compose up --build
```

The database persists in the `anka-postgis-data` named volume. To reset this
**local development database**, run `docker compose down -v`; this permanently
deletes that local volume.

## Stop

```bash
docker compose down
```

## Production warning

Do not expose this Compose configuration directly to the public internet. The API
still needs production authentication/authorization, an explicit CORS allowlist,
rate limiting, secret management, automated backup/restore, and an operational
migration/rollback process. Production credentials must be supplied by the hosting
platform's secret manager, never committed to Git. Use a managed PostgreSQL/PostGIS
service or a hardened private database network for hosted deployments.
