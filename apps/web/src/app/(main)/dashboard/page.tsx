import { MainShell } from "@/components/layout/main-shell";
import { StatusPill } from "@/components/ui/status-pill";

const tasks = [
  "受保护工作区路由会强制登录",
  "Refresh token 通过集中会话状态轮换",
  "可在“会话”页面管理设备和登录会话",
];

export default function DashboardPage() {
  return (
    <MainShell>
      <section className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <StatusPill tone="degraded">里程碑 1</StatusPill>
          <h1 className="mt-6 text-3xl font-semibold text-foreground">认证工作台</h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground">
            这里是 WealthQuant 已认证工作区的入口。第一阶段聚焦身份认证、会话安全和可扩展的基础布局，
            后续交易流程会在不绕过风控的前提下逐步接入。
          </p>
        </div>
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <h2 className="text-base font-semibold text-foreground">M1 会话基础</h2>
          <ul className="mt-4 flex flex-col gap-3">
            {tasks.map((task) => (
              <li className="rounded-md border border-border bg-muted/45 p-3 text-sm text-foreground" key={task}>
                {task}
              </li>
            ))}
          </ul>
        </div>
      </section>
    </MainShell>
  );
}
