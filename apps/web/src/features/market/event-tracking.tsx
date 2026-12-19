import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { InlineGroup } from "@/components/layout/inline-group";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { SummaryTable } from "@/components/ui/summary-table";
import { useSession } from "@/features/auth/session-context";
import { marksFor, type Entry, type useSignalJournal } from "@/features/signals/journal";
import { eventLink, stockSymbol } from "@/features/signals/context";
import { getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { anomalyStage } from "./market-anomaly-evidence";

type Snapshot = OpenApiSchemas["MarketAnomaliesRead"];
type Journal = ReturnType<typeof useSignalJournal>;

export function compareArchive(entry: Entry, current: Snapshot, previous?: Snapshot) {
  if (
    !previous ||
    !previous.trade_date ||
    previous.trade_date >= entry.day ||
    previous.status !== "ready" ||
    current.status !== "ready" ||
    current.rule_version == null ||
    previous.rule_version !== current.rule_version ||
    !previous.items ||
    previous.total !== previous.items.length ||
    !previous.rules.some((r) => r.code === entry.code)
  )
    return "归档不完整或规则版本不同，暂不比较";
  const row = previous.items.find(
    (r) => stockSymbol(r.symbol) === stockSymbol(entry.symbol) && r.code === entry.code,
  );
  if (!row) return "上一归档日未见同类记录";
  const last = anomalyStage(row);
  return last === entry.stage ? "连续命中 · " + last : last + " → " + entry.stage;
}

export function EventTracking({ entry, data, journal }: { entry: Entry; data: Snapshot; journal: Journal }) {
  const [open, setOpen] = useState(false);
  const { user, accessToken } = useSession();
  const day = data.trading_days
    ?.filter((d) => d < entry.day)
    .sort()
    .at(-1);
  const params = new URLSearchParams({
    trade_date: day ?? "",
    scope: "stock",
    q: entry.symbol,
    limit: "100",
    code: entry.code,
  });
  const prior = useQuery({
    queryKey: ["market-anomalies", user?.id, params.toString()],
    enabled: open && Boolean(day && accessToken),
    retry: false,
    staleTime: 60000,
    queryFn: ({ signal }) => getJson<Snapshot>("/api/v1/market-monitor/anomalies?" + params, accessToken!, signal),
  });
  const mark = marksFor(journal.marks, entry);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button size="sm" variant="outline">
          {mark.status}
          {mark.following && mark.status !== "跟踪中" ? " · 跟踪中" : ""}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="grid gap-3 text-sm">
        <strong>
          {entry.day} · {entry.stage}
        </strong>
        {!day ? (
          "暂无更早归档"
        ) : prior.isPending ? (
          "正在核对上次归档…"
        ) : prior.isError || prior.data?.trade_date !== day ? (
          <Button variant="outline" size="sm" onClick={() => void prior.refetch()}>
            上次归档读取失败，重试
          </Button>
        ) : (
          <div>
            <Link className="underline" href={eventLink(entry.symbol, day, entry.code, prior.data.updated_at)}>
              上一归档日 {day}
            </Link>
            <p>{compareArchive(entry, data, prior.data)}</p>
          </div>
        )}
        <InlineGroup>
          {(
            [
              ["read", "已读"],
              ["follow", "持续跟踪"],
              ["mute", "忽略本次"],
              ["reset", "恢复未读"],
            ] as const
          ).map(([action, label]) => (
            <Button
              key={action}
              size="sm"
              variant="outline"
              disabled={!journal.ready}
              onClick={() => {
                journal.mark(entry, action);
                setOpen(false);
              }}
            >
              {label}
            </Button>
          ))}
        </InlineGroup>
        <p className="text-xs text-muted-foreground">
          个人标记保存在本机，保留最近 1,000 条。新批次会重新提示。阶段变化与再次命中按个人历史标记比较。
        </p>
      </PopoverContent>
    </Popover>
  );
}

export function EventQuality({
  entries,
  journal,
  tags,
  data,
}: {
  entries: Entry[];
  journal: Journal;
  tags: (s: string) => string;
  data: Snapshot;
}) {
  const related = entries.filter((e) => tags(e.symbol)).length;
  const unread = entries.filter((e) => marksFor(journal.marks, e).pending).length;
  const groups = Array.from(new Set(entries.map((e) => e.code)));
  if (!entries.length) return null;
  const history = new Map<string, typeof journal.marks>();
  for (const m of journal.marks) {
    if (!groups.includes(m.code) || m.action === "reset" || m.day > (data.trade_date ?? "")) continue;
    const key = JSON.stringify([m.code, m.version]);
    const group = history.get(key) ?? [];
    group.push(m);
    history.set(key, group);
  }
  return (
    <details className="text-sm">
      <summary className="cursor-pointer">
        本页个股 · {entries.length} 条异动 · 自选或持仓 {related} 条 · 待查看 {unread} 条 · 规则版本{" "}
        {data.rule_version ?? "待核对"}
      </summary>
      <SummaryTable
        title="本页信号使用情况"
        headers={["规则", "命中", "涉及自选或持仓", "跟踪中", "已忽略", "处理率", "与其他规则同股"]}
        rows={groups.map((code) => {
          const rows = entries.filter((e) => e.code === code);
          return [
            data.rules.find((r) => r.code === code)?.label ?? code,
            rows.length,
            rows.filter((e) => tags(e.symbol)).length,
            rows.filter((e) => marksFor(journal.marks, e).following).length,
            rows.filter((e) => marksFor(journal.marks, e).status === "已忽略").length,
            Math.round((100 * rows.filter((e) => !marksFor(journal.marks, e).pending).length) / rows.length) + "%",
            rows.filter((e) => entries.some((other) => other.symbol === e.symbol && other.code !== code)).length,
          ];
        })}
      />
      <p className="text-xs text-muted-foreground">
        处理率含已读、跟踪和忽略，重叠按本页同一标的统计。使用情况与收益表现分开评估。
      </p>
      {history.size > 0 && (
        <SummaryTable
          title="本机处理历史 · 本页规则截至所选交易日的最近标记"
          headers={["规则", "版本", "已处理批次记录", "标的数", "跟踪", "忽略", "重复涉及同股"]}
          numeric={[2, 3, 4, 5, 6]}
          rows={Array.from(history.values(), (items) => {
            const first = items[0];
            const symbols = new Set(items.map((m) => m.symbol)).size;
            return [
              data.rules.find((r) => r.code === first.code)?.label ?? first.code,
              first.version ?? "未知",
              items.length,
              symbols,
              items.filter((m) => m.action === "follow").length,
              items.filter((m) => m.action === "mute").length,
              items.length - symbols,
            ];
          })}
        />
      )}
    </details>
  );
}
