import { MainShell } from "@/components/layout/main-shell";
import { StatusPill } from "@/components/ui/status-pill";

const actionItems = [
  "检查自选股是否触发价格提醒",
  "确认组合风险是否需要降仓或暂停交易",
  "记录今日交易理由，收盘后完成复盘",
];

const shortcuts = [
  { href: "/research?tab=watchlists", title: "自选股", description: "查看重点标的、价格阈值和最新画像。" },
  { href: "/trading?tab=portfolio", title: "组合", description: "确认现金、持仓市值和当前暴露。" },
  { href: "/trading?tab=orders", title: "订单", description: "处理待确认交易，先看风险再提交。" },
  { href: "/reviews", title: "复盘", description: "沉淀交易记录和每日判断。" },
];

const managementShortcuts = [
  { href: "/data", title: "数据同步", description: "管理行情连接、同步记录和质量提醒。" },
  { href: "/data?tab=quality", title: "行情维护", description: "检查日 K 更新、质量结果和异常输入。" },
  { href: "/research?tab=instruments", title: "证券库", description: "查询标的资料、交易单位和上市状态。" },
  { href: "/settings?tab=system", title: "系统", description: "查看数据保存、备份保护和服务可用性。" },
  { href: "/settings?tab=sessions", title: "会话", description: "管理登录设备和本地会话安全。" },
  { href: "/reviews?tab=performance", title: "收益归因", description: "查看组合表现和交易结果归因。" },
];

export default function DashboardPage() {
  return (
    <MainShell>
      <section className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <StatusPill tone="ok">今日投资</StatusPill>
          <h1 className="mt-6 text-3xl font-semibold text-foreground">把交易决定放在同一个工作台</h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground">
            从自选股、组合、策略信号、风险检查到复盘记录，按每日投资流程组织信息，减少来回切换和遗漏。
          </p>
          <div className="mt-6 grid gap-3 sm:grid-cols-3">
            <div className="rounded-md border border-border bg-surface p-4">
              <p className="text-xs font-medium text-muted-foreground">开盘前</p>
              <p className="mt-2 text-base font-semibold text-foreground">看提醒</p>
            </div>
            <div className="rounded-md border border-border bg-surface p-4">
              <p className="text-xs font-medium text-muted-foreground">交易中</p>
              <p className="mt-2 text-base font-semibold text-foreground">先风控</p>
            </div>
            <div className="rounded-md border border-border bg-surface p-4">
              <p className="text-xs font-medium text-muted-foreground">收盘后</p>
              <p className="mt-2 text-base font-semibold text-foreground">做复盘</p>
            </div>
          </div>
        </div>
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <h2 className="text-base font-semibold text-foreground">今日待办</h2>
          <ul className="mt-4 flex flex-col gap-3">
            {actionItems.map((task) => (
              <li className="rounded-md border border-border bg-muted/45 p-3 text-sm text-foreground" key={task}>
                {task}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {shortcuts.map((item) => (
          <a className="rounded-lg border border-border bg-white/90 p-5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-panel" href={item.href} key={item.href}>
            <h2 className="text-base font-semibold text-foreground">{item.title}</h2>
            <p className="mt-3 text-sm leading-6 text-muted-foreground">{item.description}</p>
          </a>
        ))}
      </section>

      <section className="mt-6 rounded-lg border border-border bg-white/90 p-5 shadow-sm">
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
            <a className="rounded-md border border-border bg-surface p-4 transition hover:border-primary/40 hover:bg-muted/45" href={item.href} key={item.href}>
              <h3 className="text-sm font-semibold text-foreground">{item.title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">{item.description}</p>
            </a>
          ))}
        </div>
      </section>
    </MainShell>
  );
}
