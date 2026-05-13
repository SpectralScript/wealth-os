# Milestone 0 Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the runnable monorepo foundation for WealthQuant Personal Trading System.

**Architecture:** Create a conservative monorepo with a Next.js web app, FastAPI API, Docker development services, CI, and project documentation. Keep domain modules as documented future boundaries, not runtime code.

**Tech Stack:** Next.js, React, TypeScript, Tailwind CSS, FastAPI, Pydantic, pytest, Docker Compose, GitHub Actions.

---

## File Structure

- Create `package.json` and root TypeScript/formatting-oriented config files for monorepo commands.
- Create `apps/web` for the Next.js App Router frontend.
- Create `apps/api` for the FastAPI backend and tests.
- Create `infra/docker` for Dockerfiles and `infra/caddy` for future reverse proxy config.
- Create `compose.dev.yml` for local services.
- Create `.github/workflows/ci.yml` for base validation.
- Expand `README.md` and add docs under `docs/`.

## Task 1: Root Monorepo Metadata

**Files:**
- Create: `package.json`
- Create: `.editorconfig`
- Modify: `.gitignore`

- [ ] **Step 1: Add root package metadata**

Create `package.json` with workspace scripts:

```json
{
  "name": "wealth-quant",
  "private": true,
  "packageManager": "npm@11.12.1",
  "workspaces": [
    "apps/*",
    "packages/*"
  ],
  "scripts": {
    "dev": "npm run dev --workspace web",
    "lint": "npm run lint --workspaces --if-present",
    "typecheck": "npm run typecheck --workspaces --if-present",
    "test": "npm run test --workspaces --if-present",
    "build": "npm run build --workspaces --if-present"
  }
}
```

- [ ] **Step 2: Add editor defaults**

Create `.editorconfig`:

```ini
root = true

[*]
charset = utf-8
end_of_line = lf
indent_style = space
indent_size = 2
insert_final_newline = true
trim_trailing_whitespace = true

[*.py]
indent_size = 4
```

- [ ] **Step 3: Update ignore rules**

Ensure `.gitignore` ignores Node, Python, env, build, and local volume artifacts.

- [ ] **Step 4: Verify root commands are discoverable**

Run: `npm --version`

Expected: npm is available.

## Task 2: FastAPI Foundation

**Files:**
- Create: `apps/api/pyproject.toml`
- Create: `apps/api/app/__init__.py`
- Create: `apps/api/app/main.py`
- Create: `apps/api/app/api/__init__.py`
- Create: `apps/api/app/api/v1/__init__.py`
- Create: `apps/api/app/api/v1/health.py`
- Create: `apps/api/app/core/__init__.py`
- Create: `apps/api/app/core/config.py`
- Create: `apps/api/app/schemas/__init__.py`
- Create: `apps/api/app/schemas/health.py`
- Create: `apps/api/tests/test_health.py`

- [ ] **Step 1: Add Python project config**

Create `apps/api/pyproject.toml` with dependencies for FastAPI, Pydantic settings, pytest, ruff, and mypy.

- [ ] **Step 2: Write failing health tests**

Create tests that assert `/`, `/health`, and `/api/v1/health` return stable JSON.

- [ ] **Step 3: Implement settings and schemas**

Add `Settings`, `HealthStatus`, `ComponentHealth`, and `HealthResponse` models.

- [ ] **Step 4: Implement API routes**

Expose root and health endpoints with explicit component statuses for API, database, cache, and object storage.

- [ ] **Step 5: Run API tests**

Run: `uv run --project apps/api pytest -q`

Expected: all API tests pass.

## Task 3: Next.js Frontend Foundation

**Files:**
- Create: `apps/web/package.json`
- Create: `apps/web/next.config.ts`
- Create: `apps/web/tsconfig.json`
- Create: `apps/web/postcss.config.mjs`
- Create: `apps/web/tailwind.config.ts`
- Create: `apps/web/src/app/layout.tsx`
- Create: `apps/web/src/app/page.tsx`
- Create: `apps/web/src/app/globals.css`
- Create: `apps/web/src/components/layout/app-shell.tsx`
- Create: `apps/web/src/components/ui/status-pill.tsx`
- Create: `apps/web/src/features/dashboard/foundation-dashboard.tsx`
- Create: `apps/web/src/lib/api-client.ts`
- Create: `apps/web/src/types/health.ts`

- [ ] **Step 1: Add Next.js package config**

Use scripts for `dev`, `lint`, `typecheck`, `test`, and `build`.

- [ ] **Step 2: Add app and styling config**

Configure Next.js, TypeScript, Tailwind, PostCSS, and global CSS tokens.

- [ ] **Step 3: Implement typed API client**

Fetch health from `NEXT_PUBLIC_API_BASE_URL`, defaulting to `http://localhost:8000`.

- [ ] **Step 4: Implement the responsive foundation screen**

Render the app shell, product identity, milestone cards, and API health panel.

- [ ] **Step 5: Verify web build**

Run: `npm run build --workspace web`

Expected: Next.js production build succeeds.

## Task 4: Docker Development Foundation

**Files:**
- Create: `compose.dev.yml`
- Create: `infra/docker/api.Dockerfile`
- Create: `infra/docker/web.Dockerfile`
- Create: `infra/caddy/Caddyfile`
- Create: `.env.example`

- [ ] **Step 1: Add development compose services**

Define `postgres`, `redis`, `api`, and `web` services with named volumes.

- [ ] **Step 2: Add Dockerfiles**

Add API and web Dockerfiles suitable for development; production image optimization is tracked in the deployment milestone.

- [ ] **Step 3: Add environment example**

Document API, web, Postgres, and Redis settings in `.env.example`.

- [ ] **Step 4: Validate compose syntax**

Run: `docker compose -f compose.dev.yml config`

Expected: compose config renders successfully.

## Task 5: CI and Documentation

**Files:**
- Create: `.github/workflows/ci.yml`
- Modify: `README.md`
- Create: `docs/architecture.md`
- Create: `docs/api.md`
- Create: `docs/deployment.md`
- Create: `docs/market_rules.md`
- Create: `docs/testing.md`

- [ ] **Step 1: Add CI workflow**

Create a pull request and main branch workflow with `contents: read`, web checks, and API checks.

- [ ] **Step 2: Expand README**

Document project purpose, local development, service layout, and safety stance.

- [ ] **Step 3: Add architecture docs**

Capture the Milestone 0 architecture and future subsystem boundaries.

- [ ] **Step 4: Add API/testing/deployment docs**

Document endpoint conventions, local validation, Docker direction, and test strategy.

- [ ] **Step 5: Final verification**

Run:

```bash
uv run --project apps/api pytest -q
npm run typecheck --workspace web
npm run build --workspace web
docker compose -f compose.dev.yml config
git status --short
```

Expected: tests/build/config pass, and git status lists only intentional Milestone 0 files.
