import Link from "next/link";

import { DataRecoveryActionGroup } from "@/components/layout/data-recovery-actions";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { InstrumentProfileRead, InstrumentRead } from "@/types/market";
import type { WatchlistRead } from "@/types/watchlist";

import {
  freshnessText,
  freshnessTone,
  listingStatusText,
} from "./research-format";
import {
  ResearchInfoTile,
  ResearchMetric,
  ResearchSection,
  ResearchStatusTile,
} from "./research-workspace-frame";

type ResearchSecurityPanelProps = {
  instruments: InstrumentRead[];
  profile: InstrumentProfileRead | null;
  watchlists: WatchlistRead[];
  onSelectInstrument: (marketCode: string, symbol: string) => void;
};

export function ResearchSecurityPanel({
  instruments,
  profile,
  watchlists,
  onSelectInstrument,
}: ResearchSecurityPanelProps) {
  const dataFreshness = profile?.data_freshness ?? null;
  const watchlistItemCount = watchlists.reduce(
    (count, watchlist) => count + watchlist.items.length,
    0,
  );

  return (
    <>
      <ResearchSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <ResearchMetric label="候选标的" value={instruments.length} />
          <ResearchMetric label="观察标的" value={watchlistItemCount} />
          <ResearchMetric label="最近日 K" value={profile?.daily_bars.length ?? 0} />
          <ResearchMetric
            label="当前标的"
            value={profile?.instrument.symbol ?? "-"}
          />
        </div>
      </ResearchSection>

      <ResearchSection
        description="统一呈现标的主数据、上市状态、交易单位和行情新鲜度。"
        title="标的画像"
      >
        {profile ? (
          <div className="grid gap-4 xl:grid-cols-[0.8fr_1.2fr]">
            <div className="grid gap-3 sm:grid-cols-2">
              <ResearchStatusTile
                detail={profile.instrument.name}
                label={profile.instrument.symbol}
                status={freshnessText(dataFreshness)}
                tone={freshnessTone(dataFreshness?.status)}
              />
              <ResearchInfoTile
                label="市场"
                value={`${profile.instrument.market.code} / ${profile.instrument.exchange.code}`}
              />
              <ResearchInfoTile
                label="状态"
                value={listingStatusText(profile.instrument.listing_status)}
              />
              <ResearchInfoTile label="每手" value={`${profile.instrument.lot_size}`} />
              <ResearchInfoTile label="最小报价单位" value={profile.instrument.tick_size} />
            </div>

            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>交易日</TableHead>
                  <TableHead>收盘</TableHead>
                  <TableHead>成交量</TableHead>
                  <TableHead>金额</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {profile.daily_bars.slice(0, 6).map((bar) => (
                  <TableRow key={bar.id}>
                    <TableCell className="font-medium text-foreground">{bar.trade_date}</TableCell>
                    <TableCell>{bar.close}</TableCell>
                    <TableCell>{bar.volume}</TableCell>
                    <TableCell>{bar.amount}</TableCell>
                  </TableRow>
                ))}
                {profile.daily_bars.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={4}>
                      <EmptyState title="暂无日 K 数据"
                        action={
                          <DataRecoveryActionGroup
                            groupLabel="日 K 数据恢复路径"
                            primaryLabel="同步行情数据"
                          />
                        }
                      >
                        暂无日 K 数据。先同步行情数据，确认复权、停牌和成交量完整后，再回到标的画像判断近期趋势。
                      </EmptyState>
                    </TableCell>
                  </TableRow>
                ) : null}
              </TableBody>
            </Table>
          </div>
        ) : (
          <EmptyState title="等待选择"
            action={
              <EmptyActionGroup label="标的选择恢复路径">
                <Button asChild size="sm">
                  <a href="#research-symbol">定位标的</a>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <a href="#research-candidate-instruments">查看候选标的</a>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/data/sources">同步证券主数据</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            尚未选择研究标的。先输入市场和代码定位标的；如果候选池为空，先同步证券主数据。
          </EmptyState>
        )}
      </ResearchSection>

      <ResearchSection
        description="候选标的和观察清单共享同一画像入口，便于统一维护研究对象范围。"
        title="标的范围"
      >
        <div className="grid gap-6 xl:grid-cols-2">
          <Table id="research-candidate-instruments">
            <TableHeader>
              <TableRow>
                <TableHead>标的</TableHead>
                <TableHead>市场</TableHead>
                <TableHead>动作</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {instruments.map((instrument) => (
                <TableRow key={instrument.id}>
                  <TableCell>
                    <div className="font-medium text-foreground">{instrument.symbol}</div>
                    <div className="mt-1 text-xs text-muted-foreground">{instrument.name}</div>
                  </TableCell>
                  <TableCell>
                    {instrument.market.code} / {instrument.exchange.code}
                  </TableCell>
                  <TableCell>
                    <Button
                      onClick={() =>
                        onSelectInstrument(instrument.market.code, instrument.symbol)
                      }
                      size="sm"
                      type="button"
                      variant="outline"
                    >
                      设为当前
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {instruments.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={3}>
                    <EmptyState title="暂无候选标的"
                      action={
                        <DataRecoveryActionGroup
                          groupLabel="候选标的恢复路径"
                          primaryLabel="同步证券主数据"
                        />
                      }
                    >
                      暂无候选标的。先同步证券主数据形成研究池，再回到标的范围筛选适合低频跟踪的证券。
                    </EmptyState>
                  </TableCell>
                </TableRow>
              ) : null}
            </TableBody>
          </Table>

          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>观察清单</TableHead>
                <TableHead>标的</TableHead>
                <TableHead>阈值</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {watchlists.flatMap((watchlist) =>
                watchlist.items.map((item) => (
                  <TableRow key={item.id}>
                    <TableCell>
                      <div className="font-medium text-foreground">{watchlist.name}</div>
                      <div className="mt-1 text-xs text-muted-foreground">
                        {watchlist.description ?? "无说明"}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Button
                        className="h-auto p-0 font-medium"
                        onClick={() => onSelectInstrument(item.market, item.symbol)}
                        type="button"
                        variant="link"
                      >
                        {item.market} / {item.symbol}
                      </Button>
                      {item.note ? (
                        <div className="mt-1 text-xs text-muted-foreground">{item.note}</div>
                      ) : null}
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-col gap-1 text-sm">
                        <span>目标 {item.target_price ?? "-"}</span>
                        <span className="text-muted-foreground">止损 {item.stop_loss_price ?? "-"}</span>
                      </div>
                    </TableCell>
                  </TableRow>
                )),
              )}
              {watchlistItemCount === 0 ? (
                <TableRow>
                  <TableCell colSpan={3}>
                    <EmptyState title="暂无观察清单"
                      action={
                        <EmptyActionGroup label="观察清单恢复路径">
                          <Button asChild size="sm">
                            <a href="#research-candidate-instruments">查看候选标的</a>
                          </Button>
                          <Button asChild size="sm" variant="outline">
                            <Link href="/data/assets">查看标准数据</Link>
                          </Button>
                        </EmptyActionGroup>
                      }
                    >
                      暂无观察清单。先从候选标的挑选需要跟踪的证券，再补充目标价、止损和研究备注，形成可复查的低频观察池。
                    </EmptyState>
                  </TableCell>
                </TableRow>
              ) : null}
            </TableBody>
          </Table>
        </div>
      </ResearchSection>
    </>
  );
}
