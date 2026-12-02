"use client";

import { ListPlus, Plus, X } from "lucide-react";
import { createContext, useContext, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import { distinctMetricSeries, metricSeriesId, type MetricSeries } from "./metric-series";

export const MetricSeriesLibrary = createContext<{
  saved: readonly MetricSeries[];
  toggle: (series: MetricSeries) => void;
}>({ saved: [], toggle: () => undefined });
export const maxMetricSeries = 8;

export const marketObservationTrigger = "h-7 gap-1.5 px-2 text-xs max-sm:size-7 max-sm:p-0 max-sm:[&>span]:hidden";

export function MetricSeriesPicker({ observation, triggerClassName, open, onOpenChange, disabled, label, children }: {
  observation?: boolean;
  triggerClassName?: string;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  disabled?: boolean;
  label?: string;
  children: ReactNode;
}) {
  const buttonLabel = observation ? "添加观察序列" : "添加因子或指标";
  return <Popover open={open} onOpenChange={onOpenChange}>
    <PopoverTrigger asChild>
      <Button variant="outline" type="button" size="sm" disabled={disabled} className={triggerClassName}
        aria-label={buttonLabel} title={buttonLabel}>
        {observation ? <ListPlus aria-hidden="true" /> : <Plus aria-hidden="true" />}<span>{buttonLabel}</span>
      </Button>
    </PopoverTrigger>
    <PopoverContent aria-label={label} align="start" className="w-80 max-w-[calc(100vw-2rem)] p-0">
      <Command label={observation ? "查找观察序列" : "查找因子或指标"}>
        <CommandInput placeholder={observation ? "搜索观察序列" : "搜索名称、标的或代码"} />
        <CommandList>
          <CommandEmpty>没有匹配的指标</CommandEmpty>
          {children}
        </CommandList>
      </Command>
    </PopoverContent>
  </Popover>;
}

type SelectionProps = {
  selected: readonly MetricSeries[];
  onChange: (items: MetricSeries[]) => void;
  required?: string;
  placement?: (item: MetricSeries) => "main" | "pane" | "built-in";
};

export function MetricSeriesChooser({ choices, selected, onChange, required, placement, hideSelection = false, triggerClassName }: SelectionProps & {
  choices: readonly MetricSeries[];
  hideSelection?: boolean;
  triggerClassName?: string;
}) {
  const { saved } = useContext(MetricSeriesLibrary);
  const [open, setOpen] = useState(false);
  const ids = new Set(selected.map(metricSeriesId));
  const available = distinctMetricSeries([...choices, ...saved]).filter((item) => !ids.has(metricSeriesId(item)));
  const full = selected.length >= maxMetricSeries;
  const groups = placement ? [
    { label: "叠加到价格主图", items: available.filter((item) => placement(item) === "main") },
    { label: "显示在下方副图", items: available.filter((item) => placement(item) === "pane") },
  ] : [{ label: undefined, items: available }];

  return <div className="flex min-w-0 flex-wrap items-center gap-2" role="group" aria-label="图表序列">
    <MetricSeriesPicker observation={Boolean(placement)} triggerClassName={triggerClassName}
      open={open} onOpenChange={setOpen} disabled={full}>
            {groups.filter(({ items }) => items.length).map(({ label, items }) => <CommandGroup key={label ?? "all"} heading={label}>
              {items.map((item) => {
                const { metric, subject } = item;
                return <CommandItem key={metricSeriesId(item)}
                  value={metricSeriesId(item)} keywords={[metric.label, metric.key, subject.name, "symbol" in subject ? subject.symbol : ""]}
                  onSelect={() => { onChange([...selected, item]); setOpen(false); }}>
                  <span className="grid min-w-0 gap-0.5">
                    <span className="break-words font-medium">{metric.label}</span>
                    <span className="break-words text-xs text-muted-foreground">{subject.name}</span>
                  </span>
                </CommandItem>;
              })}
            </CommandGroup>)}
    </MetricSeriesPicker>
    {!hideSelection ? <MetricSeriesSelection selected={selected} onChange={onChange} required={required} placement={placement} /> : null}
  </div>;
}

export function MetricSeriesSelection({ selected, onChange, required, placement }: SelectionProps) {
  const removable = selected.filter((item) => metricSeriesId(item) !== required);
  if (!removable.length) return null;
  return <div className="flex min-w-0 flex-wrap items-center gap-2" role="group" aria-label="已添加序列">
    {removable.map((item) => {
      const id = metricSeriesId(item);
      const location = placement ? placement(item) === "main" ? "主图" : "副图" : "";
      const label = `${item.subject.name} · ${item.metric.label}`;
      return <Button type="button" key={id} size="sm" variant="secondary" className="min-w-0 max-w-full"
        aria-label={`移除${label}`} title={label} onClick={() => onChange(selected.filter((series) => metricSeriesId(series) !== id))}>
        {location ? <span className="text-xs text-muted-foreground">{location}</span> : null}
        <span className="truncate">{label}</span><X aria-hidden="true" />
      </Button>;
    })}
    {selected.length >= maxMetricSeries ? <span className="text-xs text-muted-foreground">已选 {maxMetricSeries} 条序列</span> : null}
  </div>;
}
