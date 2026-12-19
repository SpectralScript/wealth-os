import { ContentLayout } from "@/components/ui/content-layout";
import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { StatusPill } from "@/components/ui/status-pill";
import { cn } from "@/lib/utils";

export type Band = { label: string; interval: string; meaning: string };
export type PercentBand = Band & { to: number; color: string };

const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
export function formatRecoveryReading(value: number | null | undefined, unit: "percent" | "number" = "percent") {
  return value == null ? "暂无数据" : (unit === "percent" ? percent : number).format(value);
}

export function GatePill({ value }: { value?: boolean | null }) {
  return <StatusPill tone={value === true ? "ok" : value === false ? "neutral" : "degraded"}>
    {value === true ? "达标" : value === false ? "未达标" : "待核验"}
  </StatusPill>;
}

export function RecoveryGate({ title, help, value, bands, current, children }: {
  title: string; help: string; value?: boolean | null; bands?: readonly Band[]; current?: Band;
  children: ReactNode;
}) {
  return <Card variant="flat" density="compact">
    <CardContent className="grid content-start gap-2">
      <div className="flex flex-wrap items-center justify-between gap-x-2">
        <div className="flex items-center gap-1">
          <h4 className="text-sm font-semibold">{title}</h4>
          <RuleHelp title={title} details={help} bands={bands} current={current} />
        </div>
        <GatePill value={value} />
      </div>
      {children}
    </CardContent>
  </Card>;
}

export function RuleHelp({ title, details, bands, current }: {
  title: string; details: string; bands?: readonly Band[]; current?: Band;
}) {
  return <Popover>
    <PopoverTrigger asChild>
      <Button variant="ghost" size="icon" type="button" className="size-8 shrink-0 text-muted-foreground"
        aria-label={`查看${title}规则`} title={`查看${title}规则`}>
        <CircleAlert className="size-4" aria-hidden="true" />
      </Button>
    </PopoverTrigger>
    <PopoverContent align="start" collisionPadding={12} aria-label={`${title}规则`}
      className="w-80 max-w-[calc(100vw-1.5rem)] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto p-3.5">
      <ContentLayout layout="grid" spacing="tight">
        <h4 className="text-sm font-semibold">{title}规则</h4>
        <p className="text-xs leading-relaxed text-muted-foreground">{details}</p>
        {bands ? <dl className="grid gap-1 border-t pt-2">{bands.map((band) => <div key={band.label}
          className={cn("grid gap-0.5 rounded-md px-2 py-1 text-xs", current === band && "bg-primary/10")}
          aria-current={current === band ? "true" : undefined}>
          <dt className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5 font-medium">
            <span>{band.label}{current === band ? <span className="ml-1 text-primary">（当前）</span> : null}</span>
            <span className="whitespace-nowrap tabular-nums">{band.interval}</span>
          </dt>
          <dd className="leading-relaxed text-muted-foreground">{band.meaning}</dd>
        </div>)}</dl> : null}
      </ContentLayout>
    </PopoverContent>
  </Popover>;
}

export function ThresholdScale({ label, value, limit, bands }: {
  label: string; value?: number | null; limit?: number | null; bands?: readonly Pick<PercentBand, "to" | "color" | "label">[];
}) {
  return <div className="grid min-w-0 gap-1.5 px-1" role="img" aria-label={
    `${label}，实测 ${formatRecoveryReading(value)}${limit == null ? "" : `，门槛 ${formatRecoveryReading(limit)}`}`
  }>
    <div className={cn("relative", limit != null && "mt-3")} aria-hidden="true">
      <div className="flex h-2 overflow-hidden rounded-full bg-muted">
        {bands?.map((band, index) => <span key={band.label} className={band.color}
          style={{ width: percent.format(band.to - (bands[index - 1]?.to ?? 0)) }} />)}
      </div>
      {limit != null ? <>
        <span className="absolute -top-0.5 h-3 border-l border-dashed border-foreground"
          style={{ left: percent.format(limit) }} />
        <span className="absolute bottom-full mb-0.5 -translate-x-1/2 whitespace-nowrap text-xs font-semibold leading-none tabular-nums"
          style={{ left: `clamp(1.5rem, ${percent.format(limit)}, calc(100% - 1.5rem))` }}>
          {percent.format(limit)}
        </span>
      </> : null}
      {value != null ? <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-card bg-foreground"
        style={{ left: percent.format(Math.min(1, Math.max(0, value))) }} /> : null}
    </div>
    <div className="flex justify-between whitespace-nowrap text-[10px] leading-none tabular-nums text-muted-foreground" aria-hidden="true">
      <span>0%</span><span>100%</span>
    </div>
  </div>;
}
