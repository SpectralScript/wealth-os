# API Guide

The API starts with stable health endpoints and will expand by versioned route groups.

## Current endpoints

```text
GET /
GET /health
GET /api/v1/health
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
- Future trading-related routes must write audit events.
- Future order routes must call risk checks before approval or submission.
