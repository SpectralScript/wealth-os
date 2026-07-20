"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { LoadingState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { fetchFxRates } from "@/lib/api/market-data";
import type { FxRateRead, FxRateSyncRead } from "@/types/market-data";

import { formatDateTime } from "./settings-format";
import { SettingsFxRateDialog } from "./settings-fx-rate-dialog";
import { SettingsFxSyncDialog } from "./settings-fx-sync-dialog";
import { SettingsEmptyState, SettingsSection } from "./settings-workspace-frame";

type SettingsFxPanelProps = {
  accessToken: string;
  canManage: boolean;
};

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

export function SettingsFxPanel({ accessToken, canManage }: SettingsFxPanelProps) {
  const [rates, setRates] = useState<FxRateRead[]>([]);
  const [lastSync, setLastSync] = useState<FxRateSyncRead | null>(null);
  const [state, setState] = useState<LoadState>({ status: "loading" });

  const loadRates = useCallback(async () => {
    setState({ status: "loading" });
    try {
      setRates(await fetchFxRates(accessToken, { limit: 50 }));
      setState({ status: "ready" });
    } catch (error: unknown) {
      setState({
        status: "error",
        error: error instanceof Error ? error.message : "FX 汇率加载失败。",
      });
    }
  }, [accessToken]);

  useEffect(() => {
    void loadRates();
  }, [loadRates]);

  const dateCountByPair = useMemo(() => {
    const values = new Map<string, Set<string>>();
    for (const rate of rates) {
      const pair = `${rate.base_currency}/${rate.quote_currency}`;
      const dates = values.get(pair) ?? new Set<string>();
      dates.add(rate.rate_date);
      values.set(pair, dates);
    }
    return values;
  }, [rates]);
  const incompletePairs = Array.from(dateCountByPair.entries())
    .filter(([, dates]) => dates.size < 2)
    .map(([pair]) => pair);

  async function handleSynced(result: FxRateSyncRead) {
    setLastSync(result);
    await loadRates();
  }

  return (
    <SettingsSection
      description="正式汇率用于跨币种账户、持仓、收益和汇兑损益核算；版本不可覆盖，并在日终账本中冻结引用。"
      title="FX 汇率与本位币估值"
    >
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap justify-end gap-2">
          <SettingsFxSyncDialog
            accessToken={accessToken}
            canManage={canManage}
            onSynced={handleSynced}
          />
          <SettingsFxRateDialog
            accessToken={accessToken}
            canManage={canManage}
            onCreated={loadRates}
          />
        </div>

        {lastSync ? (
          <Alert>
            <AlertTitle>最近一次官方同步已完成</AlertTitle>
            <AlertDescription>
              任务 {lastSync.job.job_code} 共获取 {lastSync.records_fetched} 条；
              新增 {lastSync.records_inserted} 条，复用 {lastSync.records_reused} 条
              {lastSync.quality_issue_count > 0
                ? `，并生成 ${lastSync.quality_issue_count} 个数据质量提醒。`
                : "，未发现新的数据质量问题。"}
            </AlertDescription>
          </Alert>
        ) : null}

        {incompletePairs.length > 0 ? (
          <Alert>
            <AlertTitle>汇率历史尚不完整</AlertTitle>
            <AlertDescription>
              {incompletePairs.join("、")} 目前只有一个有效日期；再补录一个不同日期后，才能建立正式外币账户并计算日度汇兑损益。
            </AlertDescription>
          </Alert>
        ) : null}

        {state.status === "loading" ? (
          <LoadingState>正在加载正式 FX 汇率...</LoadingState>
        ) : null}
        {state.status === "error" ? (
          <Alert variant="destructive">
            <AlertDescription>{state.error}</AlertDescription>
          </Alert>
        ) : null}
        {state.status === "ready" && rates.length > 0 ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>币种对</TableHead>
                <TableHead>汇率日期</TableHead>
                <TableHead>汇率</TableHead>
                <TableHead>数据源</TableHead>
                <TableHead>来源说明</TableHead>
                <TableHead>知识时间</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rates.map((rate) => (
                <TableRow key={rate.id}>
                  <TableCell className="font-medium text-foreground">
                    {rate.base_currency}/{rate.quote_currency}
                  </TableCell>
                  <TableCell>{rate.rate_date}</TableCell>
                  <TableCell>{rate.rate}</TableCell>
                  <TableCell>{rate.provider.name}</TableCell>
                  <TableCell className="max-w-72 whitespace-normal">
                    {rate.source_reference ?? "未填写"}
                  </TableCell>
                  <TableCell>{formatDateTime(rate.known_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : null}
        {state.status === "ready" && rates.length === 0 ? (
          <SettingsEmptyState title="尚无正式 FX 汇率">
            先录入常用币种对至少两个不同日期的汇率，再创建外币账户。系统不会用猜测值、即时网页价格或当前汇率回填历史。
          </SettingsEmptyState>
        ) : null}
      </div>
    </SettingsSection>
  );
}
