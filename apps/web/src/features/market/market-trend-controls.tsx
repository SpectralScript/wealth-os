"use client";

import { SlidersHorizontal } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { defaultMarketTrend, trendQualityPeriods, type MarketTrendSettings, type TrendQualityPeriod } from "./market-trend-settings";

function fromSettings(settings: MarketTrendSettings) {
  return {
    ...settings,
    ma: settings.ma.map((item) => ({ ...item, window: String(item.window) })),
    slopes: settings.slopes.map(String),
    acc: settings.acc.map(String),
    maTolerancePercent: String(settings.maTolerancePercent),
    zeroTolerancePercent: String(settings.zeroTolerancePercent),
  };
}

function validateDraft(draft: ReturnType<typeof fromSettings>): MarketTrendSettings | null {
  const ma = draft.ma.map((item) => ({ ...item, window: Number(item.window) }));
  const slopes = draft.slopes.map(Number);
  const acc = draft.acc.map(Number);
  const maTolerancePercent = Number(draft.maTolerancePercent);
  const zeroTolerancePercent = Number(draft.zeroTolerancePercent);
  const maWindows = ma.map((item) => item.window);
  const activeMa = ma.filter((item, index) => index < 3 || item.visible).map((item) => item.window);
  const valid = [activeMa, slopes, acc].every((windows) => new Set(windows).size === windows.length) &&
    [...maWindows, ...slopes, ...acc].every((window) => Number.isInteger(window) && window >= 2 && window <= 250);
  const ascending = [maWindows.slice(0, 3), slopes, acc].every((windows) =>
    windows.slice(1).every((window, i) => window > windows[i]),
  );
  if (!valid || !ascending || !draft.maTolerancePercent.trim() || !draft.zeroTolerancePercent.trim() ||
    !Number.isFinite(maTolerancePercent) || maTolerancePercent < 0 || maTolerancePercent > 20 ||
    !Number.isFinite(zeroTolerancePercent) || zeroTolerancePercent < 0 || zeroTolerancePercent > 5) return null;
  return {
    ma, slopes, acc, showSlopes: draft.showSlopes, showAcc: draft.showAcc, qualityPeriod: draft.qualityPeriod,
    maTolerancePercent, zeroTolerancePercent,
  };
}

const maLabels = ["短均线", "中均线", "长均线", "附加均线 1", "附加均线 2", "附加均线 3"];
const slopeLabels = ["短斜率", "中斜率", "长斜率"];
const accLabels = ["ACC 快线", "ACC 基准线"];

export function MarketTrendControls({ settings, onChange, daily = true, minute = false }: {
  settings: MarketTrendSettings;
  onChange: (settings: MarketTrendSettings) => void;
  daily?: boolean;
  minute?: boolean;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(() => fromSettings(settings));
  const candidate = validateDraft(draft);

  return (
    <Popover open={open} onOpenChange={(value) => { if (value) setDraft(fromSettings(settings)); setOpen(value); }}>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" className="h-7 gap-1.5 px-2 text-xs max-sm:size-7 max-sm:p-0"
          aria-label="图表指标设置" title="图表指标设置"><SlidersHorizontal aria-hidden="true" /><span className="hidden sm:inline">图表指标设置</span></Button>
      </PopoverTrigger>
      <PopoverContent align="end" aria-label={minute ? "均线设置" : "趋势指标设置"}
        className="max-h-[min(72dvh,42rem)] w-[min(92vw,31rem)] overflow-y-auto overscroll-contain">
        <form className="grid gap-4" onSubmit={(event) => {
          event.preventDefault();
          if (candidate) { onChange(candidate); setOpen(false); }
        }}>
          {!minute ? <p className="text-xs leading-5 text-muted-foreground">调整内置趋势指标的周期和显示。有成交量数据时自动显示成交量副图。</p> : null}
          <FieldSet className="gap-2">
            <FieldLegend className="mb-1">主图 · 均线 MA</FieldLegend>
            <FieldDescription className="leading-5">
              {minute ? "周期按分钟 K 线根数计。交易时段中断或分钟缺失时重新积累样本。"
                : `${daily ? "周期按交易日计。" : "周期按所选 K 线的根数计。"}短、中、长三条基准线始终参与形态判断，附加均线在开启显示后参与。`}
            </FieldDescription>
            <FieldGroup className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {draft.ma.map((item, i) => (
                <Field key={i} className="gap-1.5">
                  <FieldLabel htmlFor={`${id}-ma-${i}`}>{maLabels[i]}</FieldLabel>
                  <Input className="h-8" id={`${id}-ma-${i}`} type="number" min={2} max={250} value={item.window}
                    onChange={(event) => setDraft({ ...draft, ma: draft.ma.map((ma, index) =>
                      index === i ? { ...ma, window: event.target.value } : ma) })} />
                  <Field orientation="horizontal" className="gap-1.5">
                    <Checkbox id={`${id}-ma-visible-${i}`} checked={item.visible}
                      onCheckedChange={(value) => setDraft({ ...draft, ma: draft.ma.map((ma, index) =>
                        index === i ? { ...ma, visible: value === true } : ma) })} />
                    <FieldLabel className="text-xs font-normal" htmlFor={`${id}-ma-visible-${i}`}>显示 {maLabels[i]}</FieldLabel>
                  </Field>
                </Field>
              ))}
            </FieldGroup>
          </FieldSet>
          {!minute ? <>
          <FieldSet className="gap-2 border-t border-border pt-3">
            <FieldLegend className="mb-1">副图 · 回归斜率、加速度与趋势质量</FieldLegend>
            <FieldGroup className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {draft.slopes.map((window, i) => (
                <Field key={i} className="gap-1.5">
                  <FieldLabel htmlFor={`${id}-slope-${i}`}>{slopeLabels[i]}</FieldLabel>
                  <Input className="h-8" id={`${id}-slope-${i}`} type="number" min={2} max={250} value={window}
                    onChange={(event) => setDraft({ ...draft, slopes: draft.slopes.map((p, j) => j === i ? event.target.value : p) })} />
                </Field>
              ))}
              {draft.acc.map((window, i) => (
                <Field key={i} className="gap-1.5">
                  <FieldLabel htmlFor={`${id}-acc-${i}`}>{accLabels[i]}</FieldLabel>
                  <Input className="h-8" id={`${id}-acc-${i}`} type="number" min={2} max={250} value={window}
                    onChange={(event) => setDraft({ ...draft, acc: draft.acc.map((p, j) => j === i ? event.target.value : p) })} />
                </Field>
              ))}
            </FieldGroup>
            <FieldGroup className="grid grid-cols-2 gap-2">
              <Field orientation="horizontal" className="gap-1.5">
                <Checkbox id={`${id}-show-slopes`} checked={draft.showSlopes}
                  onCheckedChange={(value) => setDraft({ ...draft, showSlopes: value === true })} />
                <FieldLabel htmlFor={`${id}-show-slopes`}>显示回归斜率</FieldLabel>
              </Field>
              <Field orientation="horizontal" className="gap-1.5">
                <Checkbox id={`${id}-show-acc`} checked={draft.showAcc}
                  onCheckedChange={(value) => setDraft({ ...draft, showAcc: value === true })} />
                <FieldLabel htmlFor={`${id}-show-acc`}>显示加速度</FieldLabel>
              </Field>
            </FieldGroup>
            <FieldGroup>
              <Field className="gap-1.5">
                <FieldLabel htmlFor={`${id}-quality-period`}>趋势质量副图（R² / ER）</FieldLabel>
                <Select value={draft.qualityPeriod} onValueChange={(value: TrendQualityPeriod) =>
                  setDraft({ ...draft, qualityPeriod: value })}>
                  <SelectTrigger className="h-8 w-full" id={`${id}-quality-period`} aria-describedby={`${id}-quality-hint`}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="off">关闭</SelectItem>
                      {trendQualityPeriods.map((label, i) => (
                        <SelectItem key={label} value={String(i)}>{label}（{draft.slopes[i] || "—"} {daily ? "日" : "期"}）</SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
                <FieldDescription id={`${id}-quality-hint`}>短、中、长期沿用上方回归斜率周期。</FieldDescription>
              </Field>
            </FieldGroup>
          </FieldSet>
          <FieldGroup className="grid grid-cols-2 gap-2 border-t border-border pt-3">
            <Field className="gap-1.5">
              <FieldLabel htmlFor={`${id}-ma-tolerance`}>均线接近阈值（%）</FieldLabel>
              <Input className="h-8" id={`${id}-ma-tolerance`} type="number" min={0} max={20} step="any"
                value={draft.maTolerancePercent} onChange={(event) => setDraft({ ...draft, maTolerancePercent: event.target.value })} />
            </Field>
            <Field className="gap-1.5">
              <FieldLabel htmlFor={`${id}-zero-tolerance`}>近零阈值</FieldLabel>
              <Input className="h-8" id={`${id}-zero-tolerance`} type="number" min={0} max={5} step="any"
                aria-describedby={`${id}-zero-tolerance-hint`} value={draft.zeroTolerancePercent}
                onChange={(event) => setDraft({ ...draft, zeroTolerancePercent: event.target.value })} />
              <FieldDescription id={`${id}-zero-tolerance-hint`} className="text-xs leading-4">
                均线拐头、走平和斜率按 %／{daily ? "日" : "期"}。均线宽度变化和 ACC 按百分点。
              </FieldDescription>
            </Field>
          </FieldGroup>
          </> : null}
          {!candidate ? <FieldDescription role="status" className="text-danger">
            {minute ? "均线周期为 2 至 250 根，已选周期须互不重复，短周期须小于长周期。"
              : `同组周期须互不重复，且为 2 至 250 ${daily ? "日" : "期"}。短周期须小于长周期，阈值须在许可范围内。`}
          </FieldDescription> : null}
          <div className="flex justify-between gap-2">
            <Button type="button" variant="ghost" size="sm" onClick={() => setDraft(fromSettings(
              minute ? { ...settings, ma: defaultMarketTrend.ma } : defaultMarketTrend,
            ))}>恢复默认</Button>
            <Button type="submit" size="sm" disabled={!candidate}>应用</Button>
          </div>
        </form>
      </PopoverContent>
    </Popover>
  );
}
