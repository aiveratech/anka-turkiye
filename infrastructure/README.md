# Infrastructure

Infrastructure work is split between local reproducibility and hosted production operations.

## Local API + PostGIS

The repository root includes a Dockerfile and Compose setup for local backend development.
See [Local Container Setup](../docs/LOCAL_CONTAINER_SETUP.md).

The Compose stack waits for PostGIS, applies migrations in lexical order, and then
starts the API. It binds API and database ports to localhost only. The default
password is for local development and must never be reused in a hosted environment.

## Production deployment status

No hosted production environment is configured or verified by this repository yet.
Before public deployment, complete and verify:

- Authentication and authorization policies.
- Explicit CORS origin allowlist and API rate limiting.
- Secret management and rotation.
- Managed PostGIS connectivity, TLS, backups, and restore drills.
- Controlled migration execution and rollback procedure.
- HTTPS, domain, monitoring, alerting, and operational ownership.
- End-to-end browser verification against the deployed API.

Do not treat a successful CI run or a healthy local container as proof of production readiness.
