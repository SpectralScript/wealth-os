import { MainShell } from "@/components/layout/main-shell";
import { Card, CardContent } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";

const actionItems = [
  "检查自选股是否触发价格提醒",
  "确认组合风险是否需要降仓或暂停交易",
  "记录今日交易理由，收盘后完成复盘",
];

const shortcuts = [
  { href: "/research?tab=instrument-pool", title: "标的管理", description: "查看重点标的、观察阈值和最新画像。" },
  { href: "/trading?tab=portfolio", title: "组合", description: "确认现金、持仓市值和当前暴露。" },
  { href: "/trading?tab=orders", title: "订单", description: "处理待确认交易，先看风险再提交。" },
  { href: "/reviews", title: "复盘", description: "沉淀交易记录和每日判断。" },
];

const managementShortcuts = [
  { href: "/data", title: "数据中心", description: "管理数据源、同步任务和质量状态。" },
  { href: "/data?tab=quality", title: "质量监控", description: "检查待处理质量问题和异常数据影响。" },
  { href: "/research?tab=market-rules", title: "市场规则", description: "查看交易日历、交易时段和规则版本。" },
  { href: "/research?tab=strategy-validation", title: "策略验证", description: "查看策略版本、运行记录和回测结果。" },
  { href: "/settings?tab=system", title: "系统", description: "查看数据保存、备份保护和服务可用性。" },
  { href: "/settings?tab=sessions", title: "会话", description: "管理登录设备和本地会话安全。" },
  { href: "/reviews?tab=performance", title: "收益归因", description: "查看组合表现和交易结果归因。" },
];

export default function DashboardPage() {
  return (
    <MainShell>
      <section className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
            <StatusPill tone="ok">今日投资</StatusPill>
            <h1 className="mt-6 text-3xl font-semibold text-foreground">把交易决定放在同一个工作台</h1>
            <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground">
              从自选股、组合、策略信号、风险检查到复盘记录，按每日投资流程组织信息，减少来回切换和遗漏。
            </p>
            <div className="mt-6 grid gap-3 sm:grid-cols-3">
              {[
                ["开盘前", "看提醒"],
                ["交易中", "先风控"],
                ["收盘后", "做复盘"],
              ].map(([stage, action]) => (
                <Card className="bg-surface shadow-none" key={stage}>
                  <CardContent className="p-4">
                    <p className="text-xs font-medium text-muted-foreground">{stage}</p>
                    <p className="mt-2 text-base font-semibold text-foreground">{action}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
          </CardContent>
        </Card>
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
            <h2 className="text-base font-semibold text-foreground">今日待办</h2>
            <ul className="mt-4 flex flex-col gap-3">
              {actionItems.map((task) => (
                <li key={task}>
                  <Card className="bg-muted/45 shadow-none">
                    <CardContent className="p-3 text-sm text-foreground">{task}</CardContent>
                  </Card>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </section>

      <section className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {shortcuts.map((item) => (
          <Card className="bg-card/90 transition hover:-translate-y-0.5 hover:shadow-panel" key={item.href}>
            <CardContent className="p-0">
              <a className="block p-5" href={item.href}>
                <h2 className="text-base font-semibold text-foreground">{item.title}</h2>
                <p className="mt-3 text-sm leading-6 text-muted-foreground">{item.description}</p>
              </a>
            </CardContent>
          </Card>
        ))}
      </section>

      <Card className="mt-6 bg-card/90">
        <CardContent className="p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-foreground">系统管理</h2>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">
                面向技术型量化交易者保留必要的运行、数据和账户管理入口，不把关键细节藏起来。
              </p>
            </div>
          </div>
          <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {managementShortcuts.map((item) => (
              <Card className="bg-surface shadow-none transition hover:border-primary/40 hover:bg-muted/45" key={item.href}>
                <CardContent className="p-0">
                  <a className="block p-4" href={item.href}>
                    <h3 className="text-sm font-semibold text-foreground">{item.title}</h3>
                    <p className="mt-2 text-sm leading-6 text-muted-foreground">{item.description}</p>
                  </a>
                </CardContent>
              </Card>
            ))}
          </div>
        </CardContent>
      </Card>
    </MainShell>
  );
}
