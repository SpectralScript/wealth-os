# Milestone 1 Auth And Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add authenticated users, sessions, roles, audit logs, and the first auth-aware web layout.

**Architecture:** FastAPI owns authentication and persistence. Next.js owns login/register screens and an authenticated dashboard shell. Tokens are returned by the API; later frontend slices can decide cookie versus local storage policy.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, PyJWT, pwdlib, pytest, Next.js, TypeScript.

---

## Task 1: Backend Auth Foundation

**Files:**
- Modify: `apps/api/pyproject.toml`
- Create: `apps/api/app/db/base.py`
- Create: `apps/api/app/db/session.py`
- Create: `apps/api/app/models/auth.py`
- Create: `apps/api/app/schemas/auth.py`
- Create: `apps/api/app/core/security.py`
- Create: `apps/api/app/services/auth.py`
- Create: `apps/api/app/api/v1/auth.py`
- Modify: `apps/api/app/main.py`
- Create: `apps/api/tests/test_auth.py`

Steps:

- [ ] Write failing API tests for register, login, me, refresh, logout, and sessions.
- [ ] Add dependencies for SQLAlchemy, Alembic, PyJWT, pwdlib, and psycopg.
- [ ] Implement database base/session helpers.
- [ ] Implement auth models.
- [ ] Implement password hashing and token helpers.
- [ ] Implement auth service functions.
- [ ] Implement auth API routes.
- [ ] Run API tests and lint/typecheck.

## Task 2: Alembic Foundation

**Files:**
- Create: `apps/api/alembic.ini`
- Create: `apps/api/alembic/env.py`
- Create: `apps/api/alembic/versions/20260513_0001_auth_foundation.py`

Steps:

- [ ] Add Alembic configuration.
- [ ] Wire metadata from SQLAlchemy models.
- [ ] Add initial migration for auth tables.
- [ ] Verify migration imports without runtime side effects.

## Task 3: Frontend Auth Screens

**Files:**
- Create: `apps/web/src/app/(auth)/login/page.tsx`
- Create: `apps/web/src/app/(auth)/register/page.tsx`
- Create: `apps/web/src/app/(main)/dashboard/page.tsx`
- Create: `apps/web/src/components/layout/auth-shell.tsx`
- Create: `apps/web/src/components/layout/main-shell.tsx`
- Create: `apps/web/src/components/ui/button.tsx`
- Create: `apps/web/src/components/ui/input.tsx`
- Create: `apps/web/src/components/ui/card.tsx`
- Create: `apps/web/src/features/auth/login-form.tsx`
- Create: `apps/web/src/features/auth/register-form.tsx`
- Modify: `apps/web/src/lib/api-client.ts`
- Create: `apps/web/src/types/auth.ts`

Steps:

- [ ] Add typed auth request/response types.
- [ ] Add auth API client functions.
- [ ] Add reusable UI primitives.
- [ ] Add login and register forms.
- [ ] Add dashboard route in authenticated layout.
- [ ] Run frontend lint, typecheck, and build.

## Task 4: Documentation And Verification

**Files:**
- Modify: `docs/api.md`
- Modify: `docs/implementation_plan.md`
- Modify: `docs/testing.md`

Steps:

- [ ] Document auth routes.
- [ ] Document auth verification commands.
- [ ] Run full M1 slice verification.
