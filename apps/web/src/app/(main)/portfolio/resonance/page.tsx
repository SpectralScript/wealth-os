import { ResonanceWorkspace } from "@/features/resonance/workspace";

export const metadata = { title: "策略运行" };

export default async function ResonancePage({
  searchParams,
}: {
  searchParams: Promise<{ mode?: string | string[]; identity?: string; strategy?: string }>;
}) {
  const { mode, identity, strategy } = await searchParams;
  const initialMode = mode === "live" ? "live" : "history";
  return (
    <ResonanceWorkspace
      key={initialMode + identity + strategy}
      initialStrategy={typeof strategy === "string" ? strategy : ""}
      initialIdentity={initialMode !== "history" && typeof identity === "string" ? identity : ""}
      initialMode={initialMode}
    />
  );
}
