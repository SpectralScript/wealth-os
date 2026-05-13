# WealthQuant Personal Trading System

WealthQuant is a long-term personal trading system for assisted decision-making, research, risk control, order review, and operational discipline across A-share and H-share workflows.

The system is designed as production infrastructure for personal use, not as a strategy demo. The first implementation milestone focuses on a runnable engineering foundation:

- Next.js web app with a responsive foundation dashboard.
- FastAPI backend with stable health endpoints.
- Docker Compose development services for PostgreSQL and Redis.
- CI for web and API checks.
- Documentation for architecture, API, deployment, market rules, and testing.

## Safety stance

Real trading is disabled by default. Early milestones target research, simulation, order drafts, manual confirmation, auditability, and non-bypassable risk checks. Broker connectivity and small-capital automation belong to later explicit milestones.

## Repository layout

```text
apps/
  api/      FastAPI backend
  web/      Next.js frontend
docs/       Architecture and operating guides
infra/      Docker and proxy configuration
scripts/    Local operations scripts
  packages/   Shared packages reserved for later milestones
```

## Design documents

- [Technical design](docs/technical_design.md)
- [Implementation plan](docs/implementation_plan.md)
- [Architecture overview](docs/architecture.md)
- [API guide](docs/api.md)
- [Market rules](docs/market_rules.md)
- [Testing](docs/testing.md)
- [Deployment direction](docs/deployment.md)

## Local development

Start infrastructure:

```bash
docker compose -f compose.dev.yml up postgres redis
```

Run the API:

```bash
uv run --project apps/api uvicorn app.main:app --reload
```

Run the web app:

```bash
npm install
npm run dev --workspace web
```

Useful checks:

```bash
uv run --project apps/api pytest -q
npm run typecheck --workspace web
npm run build --workspace web
docker compose -f compose.dev.yml config
```

## Health endpoints

- `GET /`
- `GET /health`
- `GET /api/v1/health`

The health schema is intentionally stable so Docker, CI, and future monitoring can build on it.
