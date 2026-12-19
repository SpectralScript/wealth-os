import { ContentLayout } from "@/components/ui/content-layout";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

const months = Array.from({ length: 12 }, (_, i) => String(i + 1).padStart(2, "0"));
const percent = new Intl.NumberFormat("zh-CN", {
  style: "percent", signDisplay: "exceptZero", minimumFractionDigits: 2, maximumFractionDigits: 2,
});

export function ReturnCalendar({ returns, label = "月度收益", details }: {
  returns: ReadonlyMap<string, number | null>;
  label?: string;
  details?: ReadonlyMap<string, string>;
}) {
  const observed = Array.from(returns).filter((entry): entry is [string, number] =>
    /^\d{4}-(0[1-9]|1[0-2])$/.test(entry[0]) && Number.isFinite(entry[1]));
  const up = observed.filter(([, value]) => value > 0).length;
  const down = observed.filter(([, value]) => value < 0).length;
  const flat = observed.length - up - down;
  const ordered = [...observed].sort((a, b) => a[1] - b[1] || a[0].localeCompare(b[0]));
  const years = Array.from(new Set(Array.from(returns.keys(), (key) => key.slice(0, 4)))).sort().reverse();
  const annual = years.some((year) => returns.has(year));
  const ceiling = (length: number) => Array.from(returns).reduce((peak, [key, value]) =>
    key.length === length && value != null && Number.isFinite(value) ? Math.max(peak, Math.abs(value)) : peak, 0);
  const monthMax = ceiling(7);
  const yearMax = ceiling(4);
  if (!years.length) return <p className="text-sm text-muted-foreground">当前区间暂无月度收益记录。</p>;

  return (
    <ContentLayout layout="grid" spacing="tight">
      {observed.length > 0 && <div className="grid min-w-0 items-center gap-3 px-2 py-1 text-xs tabular-nums sm:grid-cols-[minmax(10rem,1fr)_auto_auto]">
        <div className="grid min-w-0 gap-2">
          <div className="flex flex-wrap justify-between gap-1">
            <span>正收益 {up} 个月</span><span>持平 {flat} 个月</span><span>负收益 {down} 个月</span>
          </div>
          <div className="flex h-2 overflow-hidden rounded-sm" aria-hidden>
            <span className="bg-market-rise" style={{ flex: up }} />
            <span className="bg-muted-foreground/50" style={{ flex: flat }} />
            <span className="bg-market-fall" style={{ flex: down }} />
          </div>
        </div>
        {observed.length > 1 && [ordered[ordered.length - 1], ordered[0]].map(([month, value], index) =>
          <div key={index} className="flex items-center justify-between gap-x-2 sm:grid sm:gap-y-1 sm:border-l sm:pl-4">
            <span className="text-muted-foreground">{index ? "最低月收益" : "最高月收益"} · {month}</span>
            <strong className={cn("text-sm", value > 0 && "text-market-rise", value < 0 && "text-market-fall")}>
              {percent.format(value)}
            </strong>
          </div>)}
      </div>}
      <Table density="compact" scrollLabel={annual ? "各年月度与年度复合收益" : "各年月度收益"} aria-label={label}>
        <TableHeader>
          <TableRow>
            <TableHead className="sticky left-0 z-[1] bg-muted">年份</TableHead>
            {annual && <TableHead numeric>年收益</TableHead>}
            {months.map((month) => <TableHead numeric key={month}>{Number(month)} 月</TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {years.map((year) => (
            <TableRow key={year}>
              <TableHead scope="row" className="sticky left-0 z-[1] border-r bg-card">{year}</TableHead>
              {[...(annual ? [year] : []), ...months.map((month) => year + "-" + month)].map((key) => {
                const value = returns.get(key);
                const max = key === year ? yearMax : monthMax;
                if (value == null || !Number.isFinite(value)) {
                  return <TableCell key={key} numeric className="text-muted-foreground">—</TableCell>;
                }
                const detail = details?.get(key);
                const token = value > 0 ? "--market-rise" : "--market-fall";
                const opacity = max && value ? 0.05 + 0.23 * Math.abs(value) / max : 0;
                return (
                  <TableCell key={key} numeric className={cn("px-2 text-xs", key === year && "border-r font-bold")}
                    style={{ backgroundColor: `hsl(var(${token}) / ${opacity})` }}>
                    {detail ? (
                      <Popover>
                        <PopoverTrigger asChild>
                          <Button type="button" variant="ghost" size="sm" className="h-8 px-1 text-xs underline decoration-dotted underline-offset-4"
                            aria-label={`${key} 收益 ${percent.format(value)}，查看明细`}>
                            {percent.format(value)}
                          </Button>
                        </PopoverTrigger>
                        <PopoverContent className="grid gap-2 text-sm tabular-nums">
                          <strong>{key} · {percent.format(value)}</strong>
                          <p>{detail}</p>
                        </PopoverContent>
                      </Popover>
                    ) : percent.format(value)}
                  </TableCell>
                );
              })}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="px-2 text-xs leading-5 text-muted-foreground">
        红涨绿跌，底色越深代表收益绝对值越大。{annual ? "年、月分别按各自最大绝对值着色。" : ""}破折号表示无数据。
      </p>
    </ContentLayout>
  );
}
