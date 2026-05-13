# Market Rules

Market rules are first-class data. They must not be hard-coded inside strategies.

## Core principle

Every rule set must include:

```text
market
exchange
effective_from
effective_to
rules
source
created_at
```

Backtests must select the rule version that was effective on the simulated trade date.

## Rule categories

- Trading calendar.
- Trading sessions.
- Settlement cycle.
- Lot size.
- Tick size.
- Price limit.
- Suspensions.
- Short-sale constraints.
- Fees and taxes.
- Connect eligibility.

## First markets

The first supported markets are:

- China A-shares.
- Hong Kong equities.

US equities, global ETFs, funds, bonds, options research, and multi-currency assets are later extensions.
