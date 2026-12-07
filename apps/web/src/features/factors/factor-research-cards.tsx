"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { CardGrid } from "@/components/layout/page-layout";
import { WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { useSession } from "@/features/auth/session-context";
import { fetchFactorResearchCards, type FactorResearchCard } from "@/lib/api/advantage-research";

import { FactorWorkspaceFrame } from "./factor-workspace-frame";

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
  return <FactorWorkspaceFrame active="/quant/factors/research" title="因子研究卡片"
    description="按研究用途查看因子假设、适用范围和计算定义。"
    actions={<Button asChild size="sm" variant="outline"><Link href="/research/projects">研究项目</Link></Button>}>
    {!accessToken || query.isPending ? <LoadingState>正在读取研究变量</LoadingState> : null}
    {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
    {query.data ? <>
      <Card variant="flat" density="compact">
        <WorkspaceBoardHeader title="查找研究变量" meta={<span role="status">显示 {visible.length} 项，共 {query.data.length} 项</span>} />
        <CardContent><FieldGroup layout="search">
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
        </FieldGroup></CardContent>
      </Card>
      <CardGrid align="start" className="gap-3 lg:grid-cols-2">{visible.map((card) => <FactorCard key={card.code} card={card} />)}</CardGrid>
      {!visible.length ? <EmptyState title="没有符合筛选条件的变量">可调整研究用途或搜索词。</EmptyState> : null}
    </> : null}
  </FactorWorkspaceFrame>;
}

function FactorCard({ card }: { card: FactorResearchCard }) {
  const fields = [
    ["计算口径", card.calculation], ["计算版本", card.calculation_version], ["参数", card.parameters.join("、")],
    ["研究方向", card.direction], ["适用母集", card.universe], ["数据来源", card.data_source],
    ["时间有效性", card.time_eligibility], ["缺失处理", card.missing_policy], ["主要失效条件", card.failure],
  ];
  return <Card asChild density="compact"><article>
    <CardHeader layout="section"><div className="flex flex-wrap items-center gap-2">
      <CardTitle asChild><h3>{card.name}</h3></CardTitle>
      <Badge variant="outline">{factorRoles[card.role]}</Badge>
      <Badge variant="secondary">{binding[card.binding]}</Badge>
    </div><p className="text-sm text-muted-foreground">
      {[card.code, card.category_code, card.group, card.strategies.map((code) => strategyLabel(code)).join("、")].filter(Boolean).join(" · ")}
    </p></CardHeader>
    <CardContent className="grid min-w-0 gap-3 text-sm">
      <p className="leading-relaxed">{card.hypothesis}</p>
      {card.role === "alpha" ? <p className="text-muted-foreground">待独立验证</p> : null}
      {card.code === "HOLD_MFE_MAE" ? <Link className="w-fit underline underline-offset-4" href="/research/projects">
        在研究项目查看右侧确认与多周期持有
      </Link> : null}
      {card.code === "HOLD_PGR" || card.code === "HOLD_ATR_TRAIL" ? <Link className="w-fit underline underline-offset-4" href="/research/projects">
        在持有研究查看退出与利润保护
      </Link> : null}
      <details><summary className="cursor-pointer font-medium">计算及数据口径</summary>
        <FactGrid className="mt-2" facts={fields.filter(([, value]) => value)
          .map(([label, value]) => ({ label, value }))} />
      </details>
      {Object.entries(card.evidence).map(([name, href]) =>
        <Link key={name} href={href} className="underline underline-offset-4">{name}</Link>)}
    </CardContent>
    {card.definition_ids.length ? <CardFooter className="border-t border-border">
      {card.definition_ids.map((name) => <Button key={name} asChild size="sm" variant="outline"
        className="h-auto min-h-8 max-w-full whitespace-normal text-left">
        <Link href={`/quant/factors/${name}`}><span className="break-all">{name}</span><ArrowUpRight aria-hidden="true" /></Link>
      </Button>)}
    </CardFooter> : null}
  </article></Card>;
}
