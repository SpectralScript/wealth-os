export type MarketSessionTiming = {
  open: boolean;
  nextChangeAt?: number;
  changedAt?: number;
};

function timestamp(value?: string | null) {
  const at = value ? Date.parse(value) : NaN;
  return Number.isFinite(at) ? at : undefined;
}

export function observeMarketSession(previous: MarketSessionTiming | undefined, open: boolean, nextChange?: string | null,
  now = Date.now()): MarketSessionTiming {
  const nextChangeAt = timestamp(nextChange);
  const passed = previous?.nextChangeAt != null && previous.nextChangeAt <= now;
  const changed = previous && (previous.open !== open || (passed && previous.nextChangeAt !== nextChangeAt));
  return {
    open, nextChangeAt,
    changedAt: changed ? passed ? previous.nextChangeAt : now : previous?.changedAt,
  };
}

export function chartHeadRefreshAt(refreshAt: string | null | undefined, session: MarketSessionTiming | undefined, updatedAt: number) {
  const scheduled = timestamp(refreshAt) ?? Infinity;
  const nextChange = session?.nextChangeAt != null && updatedAt < session.nextChangeAt ? session.nextChangeAt : Infinity;
  const unseenChange = session?.changedAt != null && updatedAt < session.changedAt ? session.changedAt : Infinity;
  return Math.min(scheduled, nextChange, unseenChange);
}

export function marketRefreshDelay(at: number, failed: boolean, now = Date.now()) {
  return Math.min(2_147_000_000, Math.max(failed ? 60_000 : 1_000, at - now + 1_000));
}
