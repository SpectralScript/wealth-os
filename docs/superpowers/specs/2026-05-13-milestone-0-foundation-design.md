# Milestone 0 Foundation Design

## Purpose

Milestone 0 establishes the runnable engineering foundation for WealthQuant Personal Trading System. It should make the repository feel like a production project from day one while avoiding premature implementation of strategy, broker, backtest, or real trading logic.

The first slice is intentionally narrow:

- A monorepo layout for web, API, infrastructure, scripts, and documentation.
- A Next.js frontend shell that can render a simple responsive product surface.
- A FastAPI backend with typed settings and health endpoints.
- A Docker Compose development environment with PostgreSQL and Redis.
- CI that validates formatting-adjacent checks, tests, and builds for both apps.
- Documentation that captures architecture, deployment, testing, and operational principles.

## Recommended Approach

Use a conservative monorepo scaffold:

- `apps/web` owns the Next.js application.
- `apps/api` owns the FastAPI application.
- `infra` owns Dockerfiles and service configuration.
- `scripts` owns local operations scripts.
- `docs` owns project architecture and operating guides.

This keeps the project aligned with the long-term architecture without forcing all future subsystems into existence immediately.

## Architecture

The first running system has four active services in development:

- `web`: Next.js App Router app, TypeScript, Tailwind CSS, shadcn-compatible structure.
- `api`: FastAPI app exposing `/health`, `/api/v1/health`, and component health stubs.
- `postgres`: business database foundation for later SQLAlchemy/Alembic integration.
- `redis`: cache and task-state foundation for later jobs and realtime state.

The frontend calls the backend through a configurable API base URL. The backend exposes stable health response shapes so CI, Docker health checks, and future monitoring can rely on them.

## Frontend Design

The initial frontend is not a full dashboard implementation. It should provide:

- A responsive app shell.
- A clear first screen identifying WealthQuant.
- Milestone status cards for data, strategy, risk, orders, and operations.
- A small health/status panel wired to the API when available.

The UI should be clean, professional, restrained, and suitable for later shadcn/ui expansion. The component structure should reserve `components/ui`, `components/layout`, `features`, `lib`, `stores`, and `types` so future work has obvious homes.

## Backend Design

The initial backend should provide:

- `app/main.py` with the FastAPI application factory.
- `app/core/config.py` with Pydantic settings.
- `app/schemas/health.py` with typed health response models.
- `app/api/v1/health.py` with health endpoints.
- Basic pytest coverage for health behavior.

The database and cache checks may start as configuration-aware stubs, but the route shape should allow future real dependency checks without breaking clients.

## Docker Design

Development Compose should support:

- Running PostgreSQL and Redis reliably.
- Running the API and web services when dependencies are installed.
- Named volumes for database/cache state.
- Health checks where cheap and stable.

Production Dockerfiles should be present as a foundation, but production deployment itself belongs to later milestones.

## CI Design

CI should start with practical checks:

- Web: install dependencies, lint, typecheck, unit tests when present, build.
- API: install dependencies, lint, typecheck if configured, pytest.

The workflow should use least privilege and leave deployment, image publishing, and self-hosted runners for later milestones.

## Documentation

Milestone 0 should include concise documentation for:

- Architecture overview.
- Development setup.
- API conventions.
- Deployment direction.
- Testing strategy.
- Market rule principles.

Documentation should preserve the core constraints from the product plan:

- Market rules are versioned and date-effective.
- Data sources use a `DataProvider` abstraction.
- Brokers use a `BrokerAdapter` abstraction.
- Strategies, signals, orders, risk checks, and audits are versioned or traceable.
- Real trading remains disabled until later explicit milestones.

## Error Handling

The initial implementation should avoid hiding failures:

- API health endpoints return explicit status fields.
- Frontend health calls show loading, online, degraded, or unreachable states.
- Docker services use restart policies suitable for development.
- CI fails on build or test errors.

## Testing

Minimum tests for Milestone 0:

- API health endpoint returns the expected schema.
- API root endpoint identifies the service.
- Web build succeeds.
- CI configuration references the same package manager and commands used locally.

## Out of Scope

These are intentionally not implemented in Milestone 0:

- Authentication.
- Market data ingestion.
- SQLAlchemy models and migrations.
- ClickHouse and MinIO runtime integration.
- Strategy, backtest, portfolio, risk, order, broker, and review domain logic.
- Production deployment automation.
- Real trading or broker connectivity.

## Success Criteria

Milestone 0 is complete when:

- The repository has the planned monorepo structure.
- The API app can run and answer health requests.
- The web app can run and render the foundation screen.
- Docker Compose can start the local infrastructure.
- CI has enough checks to guard basic regressions.
- The docs explain how the project is intended to grow.
