# Deployment Direction

Milestone 0 provides development Docker Compose and early Dockerfiles. Production deployment is intentionally deferred until the production deployment milestone.

## Development services

```bash
docker compose -f compose.dev.yml up postgres redis
```

The development compose file defines:

- `postgres`
- `redis`
- `api`
- `web`

## Production direction

The target production environment is a small home server managed with Docker Compose, Caddy, GitHub Actions, backups, and health checks.

Production deployment must eventually include:

- Caddy HTTPS or VPN-only access.
- API and web images built in CI.
- PostgreSQL and ClickHouse backup jobs.
- Redis persistence policy.
- MinIO object storage.
- Prometheus and Grafana.
- A restore rehearsal script.

Real broker credentials must never be stored in Git.
