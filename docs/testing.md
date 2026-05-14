# Testing

Testing should scale with risk. Trading rules, backtests, risk, and order state transitions require especially strict coverage in later milestones.

## Current checks

API:

```bash
uv run --project apps/api pytest -q
uv run --project apps/api ruff check .
uv run --project apps/api mypy app
uv run --project apps/api pytest tests/test_auth.py -q
```

Web:

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run test --workspace web -- src/features/auth/session-storage.test.ts src/features/auth/session-navigation.test.ts src/components/layout/protected-route.test.tsx
npm run build --workspace web
```

Docker:

```bash
docker compose -f compose.dev.yml config
```

## Future required suites

- Market rule scenario tests.
- Data quality checks.
- Strategy signal tests.
- Backtest golden dataset tests.
- Risk rule tests.
- Order state machine tests.
- Frontend desktop and mobile smoke tests.
