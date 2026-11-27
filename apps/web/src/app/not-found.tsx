import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageContainer } from "@/components/layout/page-layout";

export default function NotFoundPage() {
  return (
    <main>
      <PageContainer className="py-6 sm:py-8">
        <PageIntroCard
          actionItems={[
            { href: "/home", label: "前往工作台" },
            { href: "/", label: "返回公开首页", variant: "outline" },
          ]}
          description="链接可能已失效。可从工作台重新打开所需功能。"
          title="找不到页面"
        />
      </PageContainer>
    </main>
  );
}
