import { useEffect, useState } from "react";

export function usePlanClock(cutoff: number) {
  // 服务端刷新可能晚于开盘，页面到点即收起执行入口。
  const [, tick] = useState(0);
  useEffect(() => {
    const remaining = cutoff - Date.now();
    if (!(remaining > 0) || remaining > 2_147_483_647) return;
    const timer = window.setTimeout(() => tick((n) => n + 1), remaining + 1);
    return () => window.clearTimeout(timer);
  }, [cutoff]);
}
