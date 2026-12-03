"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { PageStack } from "@/components/layout/page-layout";
import { PageHeader } from "@/components/layout/page-header";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { useSession } from "@/features/auth/session-context";
import { fetchFactorResearchCards, type FactorResearchCard } from "@/lib/api/advantage-research";

export const factorRoles = { alpha: "候选收益因子", state: "状态因子", timing: "确认因子", risk: "风险因子", management: "管理因子" };
const binding = { registered: "已登记计算定义", library: "已接入量化模块", specification: "研究规格", research_output: "优势研究输出" };

export function FactorResearchCards({ initial }: { initial: string }) {
  const { accessToken, user } = useSession();
  const [role, setRole] = useState("all");
  const [term, setTerm] = useState(initial);
  const id = useId();
  const query = useQuery({ queryKey: ["factor-research-cards", user?.id],
    queryFn: ({ signal }) => fetchFactorResearchCards(accessToken!, signal), enabled: Boolean(accessToken), retry: false });
  const visible = (query.data ?? []).filter((row) => (role === "all" || row.role === role) &&
    [row.name, row.code, row.group, row.category_code ?? ""].some((field) => field.toLowerCase().includes(term.trim().toLowerCase())));
  return <PageStack>
    <PageHeader title="因子研究卡片" actionItems={[
      { href: "/quant/factors", label: "因子计算目录", variant: "outline" },
      { href: "/research/projects", label: "研究项目", variant: "outline" },
    ]} />
    {!accessToken || query.isPending ? <LoadingState>正在读取研究变量</LoadingState> : null}
    {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
    {query.data ? <>
      <FieldGroup layout="search">
        <Field><FieldLabel htmlFor={`${id}-search`}>搜索变量</FieldLabel>
          <Input type="search" id={`${id}-search`} value={term} onChange={(event) => setTerm(event.target.value)}
            placeholder="名称、编码或类别" />
        </Field>
        <Field><FieldLabel htmlFor={`${id}-role`}>研究用途</FieldLabel>
          <Select value={role} onValueChange={setRole}><SelectTrigger id={`${id}-role`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup><SelectItem value="all">全部用途</SelectItem>
              {Object.entries(factorRoles).map(([key, title]) => <SelectItem key={key} value={key}>{title}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
      </FieldGroup>
      <p className="text-sm text-muted-foreground" role="status">显示 {visible.length} 项，共 {query.data.length} 项</p>
      <div className="grid items-start gap-3 lg:grid-cols-2">{visible.map((card) => <FactorCard key={card.code} card={card} />)}</div>
      {!visible.length ? <EmptyState title="没有符合筛选条件的变量">可调整研究用途或搜索词。</EmptyState> : null}
    </> : null}
  </PageStack>;
}

function FactorCard({ card }: { card: FactorResearchCard }) {
  const fields = [
    ["计算口径", card.calculation], ["计算版本", card.calculation_version], ["参数", card.parameters.join("、")],
    ["研究方向", card.direction], ["适用母集", card.universe], ["数据来源", card.data_source],
    ["时间有效性", card.time_eligibility], ["缺失处理", card.missing_policy], ["主要失效条件", card.failure],
  ];
  return <Card>
    <CardHeader><div className="flex flex-wrap items-center gap-2">
      <CardTitle asChild><h2>{card.name}</h2></CardTitle>
      <Badge variant="outline">{factorRoles[card.role]}</Badge>
      <Badge variant="secondary">{binding[card.binding]}</Badge>
    </div><p className="text-sm text-muted-foreground">
      {[card.code, card.category_code, card.group, card.strategies.map((code) => strategyLabel(code)).join("、")].filter(Boolean).join(" · ")}
    </p></CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-2 text-sm">
      <p>{card.hypothesis}</p>
      {card.role === "alpha" ? <p className="text-muted-foreground">待独立验证</p> : null}
      {card.code === "HOLD_MFE_MAE" ? <Link className="w-fit underline underline-offset-4" href="/research/projects">
        在研究项目查看右侧确认与多周期持有
      </Link> : null}
      {card.code === "HOLD_PGR" || card.code === "HOLD_ATR_TRAIL" ? <Link className="w-fit underline underline-offset-4" href="/research/projects">
        在持有研究查看退出与利润保护
      </Link> : null}
      {card.definition_ids.length ? <ul className="flex flex-wrap gap-3">{card.definition_ids.map((name) =>
        <li key={name}><Link className="underline underline-offset-4" href={`/quant/factors/${name}`}>{name}</Link></li>)}</ul> : null}
      <details><summary className="cursor-pointer font-medium">计算及数据口径</summary>
        <dl className="mt-2 grid gap-2">{fields.map(([label, value]) => <div key={label}>
          <dt className="text-muted-foreground">{label}</dt><dd className="break-words">{value}</dd>
        </div>)}</dl>
      </details>
      {Object.entries(card.evidence).map(([name, href]) =>
        <Link key={name} href={href} className="underline underline-offset-4">{name}</Link>)}
    </CardContent>
  </Card>;
}
