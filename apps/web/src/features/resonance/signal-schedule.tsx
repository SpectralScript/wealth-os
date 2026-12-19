import { ScheduleNode } from "./schedule-node";
import { ScheduleHistory } from "./schedule-history";
import { CalendarClock, Repeat2 } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { todayChinaIsoDate } from "@/lib/time";
import { benchmarkLabel, type ScheduleEvent, type Summary } from "./model";
import { usePlanClock } from "./use-plan-clock";

const stages = {
  auction: ["盘前核验", "核验行情和委托价格，数据未齐时重试。"],
  warning: ["风险警示复核", "按需复查当日名单。若委托有变，请核对券商已报订单。"],
  cutoff: ["本次开盘计划截止", "截止后仅供记账，请勿继续按原计划委托。"],
  weekly: ["周度配置检查", "配置发布后，按最新账本更新信号。"],
  close: ["盘后检查", "按收盘数据和持仓更新开盘计划。"],
  recovery: ["数据补查", "数据仍有缺口时自动重试，恢复后停止。"],
};

function dateLabel(day: string) {
  const weekday = new Date(day).getUTCDay();
  return day.slice(5).replace("-", "/") + " " +
    (day === todayChinaIsoDate() ? "今天" : "周" + "日一二三四五六"[weekday]);
}

function Timeline({ events }: { events: ScheduleEvent[] }) {
  const [selected, select] = useState("");
  const now = Date.now();
  const upcoming = events.filter((event) => Date.parse(event.at) > now);
  usePlanClock(Date.parse(upcoming[0]?.at ?? ""));
  const days = [...new Set(upcoming.map(({ at }) => at.slice(0, 10)))];
  if (!days.length) return <p className="text-sm text-muted-foreground">正在更新日程</p>;
  return (
    <Tabs value={days.includes(selected) ? selected : days[0]} onValueChange={select}>
      <TabsList level={2} aria-label="运行日期">
        {days.map((day) => (
          <TabsTrigger className="flex-1 px-1" key={day} value={day}>
            <time dateTime={day}>{dateLabel(day)}</time>
          </TabsTrigger>
        ))}
      </TabsList>
      {days.map((day) => {
        const groups: ScheduleEvent[][] = [];
        for (const event of upcoming) {
          if (!event.at.startsWith(day)) continue;
          const last = groups.at(-1);
          if (last && last[0].kind === event.kind && ["auction", "warning"].includes(event.kind)) {
            last.push(event);
          } else groups.push([event]);
        }
        return (
          <TabsContent key={day} value={day}>
            <ol aria-label={day + " 运行日程"}>
              {groups.map(([first, ...later], index) => {
                const next = first === upcoming[0];
                const repeated = groups.findIndex(([event]) => event.kind === first.kind) !== index;
                const [title, description] = stages[first.kind];
                return (
                  <ScheduleNode
                    key={first.at}
                    tone={next ? "next" : first.kind === "cutoff" ? "warning" : "future"}
                    time={<time dateTime={first.at}>{first.at.slice(11, 16)}</time>}
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <strong className={first.kind === "cutoff" ? "text-warning" : ""}>{title}</strong>
                      {next && <Badge variant="secondary" className="bg-primary/10 text-primary">下一项</Badge>}
                    </div>
                    {!repeated && (
                      <p className="text-xs leading-5 text-muted-foreground">
                        {first.kind === "auction" && !later.length ? "核验行情和委托价格。" : description}
                      </p>
                    )}
                    {later.length > 0 && (
                      <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs tabular-nums text-muted-foreground">
                        <span>按需重试</span>
                        {later.map(({ at }) => <time key={at} dateTime={at}>{at.slice(11, 16)}</time>)}
                      </div>
                    )}
                  </ScheduleNode>
                );
              })}
            </ol>
          </TabsContent>
        );
      })}
    </Tabs>
  );
}

export function SignalSchedule({ run, inline = false }: { run: Summary; inline?: boolean }) {
  const events = run.signal_timing?.schedule;
  const upcoming = run.active && !run.paused && events?.length;
  if (run.delisted) return null;
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant={inline ? "link" : "outline"} size={inline ? "sm" : "default"}
          className={inline ? "justify-self-start px-0" : undefined}>
          <CalendarClock aria-hidden />
          运行日程
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>运行日程</DialogTitle>
          <DialogDescription>{benchmarkLabel(run.strategy)} · 北京时间</DialogDescription>
        </DialogHeader>
        <Tabs defaultValue={upcoming ? "upcoming" : "past"}>
          <TabsList aria-label="日程范围">
            {upcoming ? <TabsTrigger value="upcoming">后续安排</TabsTrigger> : null}
            <TabsTrigger value="past">执行记录</TabsTrigger>
          </TabsList>
          {upcoming && events ? (
            <TabsContent value="upcoming" className="grid gap-4">
              <Timeline events={events} />
              <div className="grid gap-1 rounded-lg bg-muted/60 p-3 text-xs leading-5 text-muted-foreground">
                <span className="inline-flex items-center gap-1 font-medium text-foreground">
                  <Repeat2 className="size-4" aria-hidden />按需更新
                </span>
                <p>补录或更正成交影响后续信号时，确认入账后自动重算。</p>
                <p>以上为预计时点，休市或数据未齐时可能不产生新信号。</p>
              </div>
            </TabsContent>
          ) : null}
          <TabsContent value="past">
            <ScheduleHistory run={run} stages={stages} />
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}
