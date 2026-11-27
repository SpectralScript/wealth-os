import { Suspense } from "react";

import { LoadingState } from "@/components/ui/feedback-state";
import { FactorComparisonWorkspace } from "@/features/factors/factor-comparison-workspace";

export const metadata = { title: "因子比较与筛选" };

export default function FactorComparisonPage() {
  return (
    <Suspense fallback={<LoadingState>正在打开因子比较</LoadingState>}>
      <FactorComparisonWorkspace />
    </Suspense>
  );
}
