import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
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
} from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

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
            <Card className="bg-muted/20 shadow-none">
              <CardContent className="p-4">
                <StatusPill tone={freshnessTone(dataFreshness?.status)}>
                  {freshnessText(dataFreshness)}
                </StatusPill>
                <h3 className="mt-4 text-2xl font-semibold text-foreground">
                  {profile.instrument.symbol}
                </h3>
                <p className="mt-2 text-sm text-muted-foreground">{profile.instrument.name}</p>
                <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
                  <div>
                    <dt className="text-xs text-muted-foreground">市场</dt>
                    <dd className="mt-1 font-medium text-foreground">
                      {profile.instrument.market.code} / {profile.instrument.exchange.code}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">状态</dt>
                    <dd className="mt-1 font-medium text-foreground">
                      {profile.instrument.listing_status}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">每手</dt>
                    <dd className="mt-1 font-medium text-foreground">{profile.instrument.lot_size}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">最小报价单位</dt>
                    <dd className="mt-1 font-medium text-foreground">{profile.instrument.tick_size}</dd>
                  </div>
                </dl>
              </CardContent>
            </Card>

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
                      <EmptyState>暂无日 K 数据。</EmptyState>
                    </TableCell>
                  </TableRow>
                ) : null}
              </TableBody>
            </Table>
          </div>
        ) : (
          <EmptyState title="等待选择">请先在顶部选择市场和标的代码。</EmptyState>
        )}
      </ResearchSection>

      <ResearchSection
        description="候选标的和观察清单共享同一画像入口，便于统一维护研究对象范围。"
        title="标的范围"
      >
        <div className="grid gap-6 xl:grid-cols-2">
          <Table>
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
                  <TableCell className="text-muted-foreground" colSpan={3}>
                    暂无候选标的。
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
              {watchlists.length === 0 ? (
                <TableRow>
                  <TableCell className="text-muted-foreground" colSpan={3}>
                    暂无观察清单。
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
