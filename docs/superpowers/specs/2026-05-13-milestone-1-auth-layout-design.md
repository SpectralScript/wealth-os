# Milestone 1 Auth And Layout Design

## Purpose

Milestone 1 turns the Milestone 0 shell into an authenticated application foundation. It introduces users, roles, login sessions, token rotation, audit logs, and the first authenticated web layout.

## Scope

This milestone includes:

- SQLAlchemy and Alembic foundation.
- User, role, user-role, login-session, and audit-log persistence.
- Password hashing.
- JWT access tokens.
- Refresh token rotation.
- Auth API routes.
- Auth-aware frontend routes for login, register, and dashboard layout.

This milestone does not include market data, strategies, portfolios, risk, or trading logic.

## Backend Design

Authentication uses:

- `users` for identity.
- `roles` and `user_roles` for authorization foundation.
- `login_sessions` for refresh token state and device/session tracking.
- `audit_logs` for login, logout, register, refresh, and session revoke events.

The API exposes:

```text
POST /api/v1/auth/register
POST /api/v1/auth/login
POST /api/v1/auth/refresh
POST /api/v1/auth/logout
GET  /api/v1/auth/me
GET  /api/v1/auth/sessions
DELETE /api/v1/auth/sessions/{id}
```

Access tokens are short-lived JWTs. Refresh tokens are opaque random strings stored as SHA-256 hashes. Refresh rotates the session token hash.

## Frontend Design

The frontend adds route groups:

```text
src/app/(auth)/login
src/app/(auth)/register
src/app/(main)/dashboard
```

The first version may use local form state and typed API calls. Full shadcn component installation can be layered once the auth flow is stable.

## Security Rules

- Passwords are never stored in plaintext.
- Refresh tokens are never stored in the database directly.
- Failed login attempts do not reveal whether an email exists.
- Logout revokes the current refresh session.
- Session delete writes an audit event.
- Role checks are prepared but only basic authenticated access is required in this milestone.

## Testing

Backend tests must cover:

- Register creates a user and audit log.
- Duplicate register fails.
- Login returns tokens.
- Wrong password fails.
- `/me` requires access token.
- Refresh rotates refresh token.
- Logout revokes session.
- Session deletion revokes a session.

Frontend tests can start with build/typecheck and later add component tests once forms stabilize.
