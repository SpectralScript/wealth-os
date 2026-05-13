# Architecture

WealthQuant uses a monorepo with separate application boundaries for the frontend, backend, infrastructure, scripts, and documentation.

## Milestone 0 runtime

```text
Next.js web app
  -> FastAPI API
      -> PostgreSQL foundation
      -> Redis foundation
```

Milestone 0 keeps the runtime light. PostgreSQL and Redis are available through Docker Compose, while domain modules such as market data, strategies, risk, and orders are captured as future boundaries.

## Long-term boundaries

- `DataProvider`: all market, fundamental, announcement, and news sources must enter through provider adapters.
- `BrokerAdapter`: all broker connectivity must enter through broker adapters.
- `MarketRuleSet`: market rules must be versioned and date-effective.
- `StrategyVersion`: strategies must be reproducible with parameter, data, and rule snapshots.
- `RiskCheck`: every trading action must produce auditable risk evidence.
- `OrderPlan`: early trading flows produce drafts for manual approval before execution.

## Frontend

`apps/web` uses Next.js App Router and keeps shadcn-compatible folders:

- `src/app` for routes and layouts.
- `src/components/ui` for reusable UI primitives.
- `src/components/layout` for shells and navigation.
- `src/features` for business surfaces.
- `src/lib` for clients and helpers.
- `src/types` for API-facing types.

## Backend

`apps/api` uses FastAPI with typed settings and response schemas:

- `app/main.py` creates the application.
- `app/api/v1` owns versioned routes.
- `app/core` owns settings and shared infrastructure.
- `app/schemas` owns response contracts.
- `tests` owns pytest coverage.
