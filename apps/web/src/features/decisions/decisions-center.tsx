"use client";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { useSession } from "@/features/auth/session-context";
import { WealthOsTradingCenter } from "@/features/trading/wealth-os-trading-center";

export function DecisionsCenter() {
  const { accessToken } = useSession();

  return (
    <PageStack>
      <PageIntroCard
        actionItems={[
          { href: "/decisions/proposals", label: "审阅调整建议" },
          { href: "/risk/issues", label: "检查风险" },
          { href: "/reviews/decisions", label: "进入复盘" },
        ]}
        actionsLabel="投资决策入口"
        description="将调整建议、证据、本人判断和已发生的外部事实分开呈现；WealthOS 不连接券商，也不自动执行。"
        title="投资决策"
      />
      <WealthOsTradingCenter
        accessToken={accessToken}
        showIntro={false}
        workspace="records"
      />
    </PageStack>
  );
}
