import { MainShell } from "@/components/layout/main-shell";
import { StatusPill } from "@/components/ui/status-pill";

const tasks = [
  "Protected workspace routes enforce login",
  "Refresh tokens rotate through centralized session state",
  "Device and session management is available under Sessions",
];

export default function DashboardPage() {
  return (
    <MainShell>
      <section className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <StatusPill tone="degraded">Milestone 1</StatusPill>
          <h1 className="mt-6 text-3xl font-semibold text-foreground">Authenticated dashboard</h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground">
            This route is the landing surface for the authenticated WealthQuant workspace. The first
            slice focuses on identity, session safety, and a layout that can grow into trading
            workflows without bypassing risk controls.
          </p>
        </div>
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <h2 className="text-base font-semibold text-foreground">M1 session foundation</h2>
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
