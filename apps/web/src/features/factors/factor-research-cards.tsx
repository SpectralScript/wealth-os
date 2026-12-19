"use client";

import { ActionLink } from "@/components/layout/action-link";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { FilterPanel } from "@/components/layout/filter-panel";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { PagedItems } from "@/components/ui/paged-items";
import { InputField } from "@/components/ui/input-field";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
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
    {query.data ? <WorkspaceGroup aria-label="研究变量筛选与对照">
      <FilterPanel summary={`匹配 ${visible.length} 项，共 ${query.data.length} 项`}
        active={[term.trim(), role === "all" ? "" : factorRoles[role as keyof typeof factorRoles]].filter(Boolean)}
        onReset={() => { setTerm(""); setRole("all"); }}>
        <FieldGroup layout="search">
          <InputField label="搜索变量" type="search" id={`${id}-search`} value={term} onChange={(event) => setTerm(event.target.value)}
            placeholder="名称、编码或类别" />
          <Field><FieldLabel htmlFor={`${id}-role`}>研究用途</FieldLabel>
            <Select value={role} onValueChange={setRole}><SelectTrigger id={`${id}-role`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup><SelectItem value="all">全部用途</SelectItem>
                {Object.entries(factorRoles).map(([key, title]) => <SelectItem key={key} value={key}>{title}</SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field>
        </FieldGroup>
      </FilterPanel>
      {visible.length ? (
        <PagedItems key={JSON.stringify([role, term])} label="因子研究卡片" items={visible} size={10}>
          {(items) => (
            <Table aria-label="因子研究列表" className="table-fixed">
              <TableColumns columns={[
                { label: "因子", className: "lg:w-[30%]" },
                { label: "研究用途与状态", className: "hidden w-40 sm:table-cell" },
                { label: "研究假设", className: "hidden lg:table-cell" },
                { label: "操作", className: "w-24 text-right" },
              ]} />
              <TableBody>
                {items.map((card) => (
                  <TableRow key={card.code}>
                    <TableCell className="[overflow-wrap:anywhere]">
                      <strong className="font-semibold">{card.name}</strong>
                      <p className="mt-1 text-xs text-muted-foreground">{card.code} · {card.group}</p>
                      <p className="mt-1 text-xs sm:hidden">{factorRoles[card.role]} · {binding[card.binding]}</p>
                      <p className="mt-1 line-clamp-2 text-muted-foreground lg:hidden">{card.hypothesis}</p>
                    </TableCell>
                    <TableCell className="hidden sm:table-cell">
                      <Badge variant="outline">{factorRoles[card.role]}</Badge>
                      <p className="mt-1 text-xs text-muted-foreground">{binding[card.binding]}</p>
                    </TableCell>
                    <TableCell className="hidden lg:table-cell">
                      <p className="line-clamp-2 leading-relaxed [overflow-wrap:anywhere]">{card.hypothesis}</p>
                    </TableCell>
                    <TableCell className="text-right"><FactorDetails card={card} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </PagedItems>
      ) : <EmptyState title="没有符合筛选条件的变量">可调整研究用途或搜索词。</EmptyState>}
    </WorkspaceGroup> : null}
  </FactorWorkspaceFrame>;
}

function FactorDetails({ card }: { card: FactorResearchCard }) {
  const fields = [
    ["计算口径", card.calculation], ["计算版本", card.calculation_version], ["参数", card.parameters.join("、")],
    ["研究方向", card.direction], ["适用母集", card.universe], ["数据来源", card.data_source],
    ["时间有效性", card.time_eligibility], ["缺失处理", card.missing_policy], ["主要失效条件", card.failure],
  ];
  return <Dialog>
    <DialogTrigger asChild>
      <Button size="sm" variant="outline" aria-label={`查看${card.name}详情`}>详情</Button>
    </DialogTrigger>
    <DialogContent size="wide" bodyClassName="[overflow-wrap:anywhere]">
      <DialogHeader>
        <DialogTitle>{card.name}</DialogTitle>
        <DialogDescription>
          {[card.code, card.category_code, card.group, card.strategies.map((code) => strategyLabel(code)).join("、")].filter(Boolean).join(" · ")}
        </DialogDescription>
      </DialogHeader>
      <InlineGroup>
        <Badge variant="outline">{factorRoles[card.role]}</Badge>
        <Badge variant="secondary">{binding[card.binding]}</Badge>
      </InlineGroup>
      <p className="leading-relaxed">{card.hypothesis}</p>
      {card.role === "alpha" ? <p className="text-muted-foreground">待独立验证</p> : null}
      {card.code === "HOLD_MFE_MAE" ? <ActionLink href="/research/projects">
        在研究项目查看右侧确认与多周期持有
      </ActionLink> : null}
      {card.code === "HOLD_PGR" || card.code === "HOLD_ATR_TRAIL" ? <ActionLink href="/research/projects">
        在持有研究查看退出与利润保护
      </ActionLink> : null}
      <section className="border-t pt-3">
        <h3 className="font-medium">计算及数据口径</h3>
        <FactGrid className="mt-2" facts={fields.filter(([, value]) => value)
          .map(([label, value]) => ({ label, value }))} />
      </section>
      {Object.entries(card.evidence).map(([name, href]) =>
        <ActionLink key={name} href={href}>{name}</ActionLink>)}
      {card.definition_ids.length ? <InlineGroup className="border-t pt-3">
        {card.definition_ids.map((name) => <Button key={name} asChild size="sm" variant="outline"
          className="h-auto min-h-8 max-w-full whitespace-normal text-left">
          <Link href={`/quant/factors/${name}`}><span className="break-all">{name}</span><ArrowUpRight aria-hidden="true" /></Link>
        </Button>)}
      </InlineGroup> : null}
    </DialogContent>
  </Dialog>;
}
