# API Guide

The API starts with stable health endpoints and will expand by versioned route groups.

## Current endpoints

```text
GET /
GET /health
GET /api/v1/health
POST /api/v1/auth/register
POST /api/v1/auth/login
POST /api/v1/auth/refresh
POST /api/v1/auth/logout
GET /api/v1/auth/me
GET /api/v1/auth/sessions
DELETE /api/v1/auth/sessions/{id}
```

`/health` and `/api/v1/health` return the same shape:

```json
{
  "service": "WealthQuant API",
  "environment": "development",
  "status": "OK",
  "version": "0.1.0",
  "checked_at": "2026-05-13T00:00:00Z",
  "components": [
    {
      "name": "api",
      "status": "OK",
      "message": "FastAPI application is serving requests."
    }
  ]
}
```

## Conventions

- Public API routes use `/api/v1`.
- Health routes remain available at the root for simple infrastructure checks.
- Response models are declared with Pydantic.
- Access tokens use `Authorization: Bearer <token>`.
- Refresh tokens are opaque strings; only hashes are stored server-side.
- The frontend stores the current token pair through a single session provider instead of direct page-level localStorage writes.
- If `/auth/me` rejects a stored access token, the frontend attempts `/auth/refresh` once, persists the rotated pair, and retries from authenticated state.
- Future trading-related routes must write audit events.
- Future order routes must call risk checks before approval or submission.

## Auth

Register and login return:

```json
{
  "access_token": "jwt",
  "refresh_token": "opaque-token",
  "token_type": "bearer",
  "user": {
    "id": "uuid",
    "email": "investor@example.com",
    "display_name": "Long Term Investor",
    "is_active": true,
    "roles": ["admin"]
  }
}
```

Refresh rotates the refresh token. Logout and session deletion revoke refresh sessions. The session list powers the frontend device/session management page at `/settings/sessions`.

Session list entries include token hint and device metadata:

```json
{
  "id": "uuid",
  "refresh_token_hint": "ab12cd34",
  "user_agent": "Mozilla/5.0 ...",
  "ip_address": "127.0.0.1",
  "created_at": "2026-05-14T00:00:00Z",
  "last_used_at": "2026-05-14T00:00:00Z",
  "expires_at": "2026-06-13T00:00:00Z",
  "revoked_at": null
}
```
