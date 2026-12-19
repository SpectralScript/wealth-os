"use client";

import { CalendarIcon } from "lucide-react";
import { useMemo, useState, type ComponentProps } from "react";
import { zhCN } from "react-day-picker/locale";

import { Button } from "@/components/ui/button";
import { Calendar, CalendarDayButton } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

const navigationLabels = {
  labelMonthDropdown: () => "选择月份",
  labelYearDropdown: () => "选择年份",
  labelNext: () => "下个月",
  labelPrevious: () => "上个月",
};

function parseLocalDate(value: string) {
  if (!value) {
    return undefined;
  }
  const [year, month, day] = value.split("-").map(Number);
  if (!year || !month || !day) {
    return undefined;
  }
  return new Date(year, month - 1, day);
}

function parseLocalMonth(value: string) {
  if (!value) {
    return undefined;
  }
  const [year, month] = value.split("-").map(Number);
  if (!year || !month) {
    return undefined;
  }
  return new Date(year, month - 1, 1);
}

function formatLocalDate(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function formatLocalMonth(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  return `${year}-${month}`;
}

type PickerBaseProps = {
  "aria-label": string;
  className?: string;
  disabled?: boolean;
  id?: string;
  placeholder?: string;
};

type DatePickerProps = PickerBaseProps & {
  "aria-describedby"?: string;
  /** 限定可选日期（YYYY-MM-DD），空数组表示当前没有可选项。 */
  availableDates?: readonly string[];
  /** 在日历数字下方显示短注，同时为读屏提供说明。 */
  dayNotes?: ReadonlyMap<string, string>;
  maxDate?: string;
  minDate?: string;
  onChange: (value: string) => void;
  value: string;
};

function DatePicker({
  "aria-label": ariaLabel,
  "aria-describedby": ariaDescribedBy,
  availableDates,
  dayNotes,
  className,
  disabled,
  id,
  maxDate,
  minDate,
  onChange,
  placeholder = "选择日期",
  value,
}: DatePickerProps) {
  const [open, setOpen] = useState(false);
  const selected = parseLocalDate(value);
  const allowed = useMemo(
    () =>
      availableDates &&
      new Set(
        availableDates.filter((day) => (!minDate || day >= minDate) && (!maxDate || day <= maxDate)).sort(),
      ),
    [availableDates, minDate, maxDate],
  );
  const choices = allowed && [...allowed];
  const maximum = parseLocalDate(choices?.at(-1) ?? maxDate ?? "");
  const minimum = parseLocalDate(choices?.[0] ?? minDate ?? "");
  const components = useMemo(
    () =>
      dayNotes
        ? {
            DayButton: function NotedDay(props: ComponentProps<typeof CalendarDayButton>) {
              const note = !props.disabled ? dayNotes.get(formatLocalDate(props.day.date)) : undefined;
              return (
                <CalendarDayButton
                  {...props}
                  aria-description={note}
                  className={cn(props.className, "gap-0.5 [&>span]:opacity-100")}
                >
                  {props.children}
                  {note && (
                    <span className={cn("whitespace-nowrap", !props.modifiers.selected && "text-primary")}>
                      {note}
                    </span>
                  )}
                </CalendarDayButton>
              );
            },
          }
        : undefined,
    [dayNotes],
  );

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          aria-label={ariaLabel}
          aria-describedby={ariaDescribedBy}
          className={cn("w-full justify-start font-normal", !value && "text-muted-foreground", className)}
          disabled={disabled || allowed?.size === 0}
          id={id}
          type="button"
          variant="outline"
        >
          <CalendarIcon data-icon="inline-start" />
          {value || placeholder}
          {dayNotes?.get(value) && (
            <span className="ml-auto text-xs text-muted-foreground">{dayNotes.get(value)}</span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        className={cn(
          "w-auto p-0",
          allowed &&
            "max-h-[var(--radix-popover-content-available-height)] overflow-y-auto overscroll-contain",
        )}
      >
        <Calendar
          captionLayout="dropdown"
          autoFocus={!!allowed}
          defaultMonth={selected ?? (allowed ? maximum : undefined)}
          components={components}
          className={dayNotes ? "[--cell-size:2.5rem]" : undefined}
          disabled={
            allowed
              ? (date) => !allowed.has(formatLocalDate(date))
              : [...(minimum ? [{ before: minimum }] : []), ...(maximum ? [{ after: maximum }] : [])]
          }
          endMonth={allowed ? maximum : undefined}
          startMonth={minimum}
          labels={navigationLabels}
          locale={zhCN}
          mode="single"
          onSelect={(date) => {
            if (date && (!allowed || allowed.has(formatLocalDate(date)))) {
              onChange(formatLocalDate(date));
              setOpen(false);
            }
          }}
          selected={selected}
        />
      </PopoverContent>
    </Popover>
  );
}

type MonthPickerProps = PickerBaseProps & {
  onChange: (value: string) => void;
  value: string;
};

function MonthPicker({
  "aria-label": ariaLabel,
  className,
  disabled,
  id,
  onChange,
  placeholder = "选择月份",
  value,
}: MonthPickerProps) {
  const [open, setOpen] = useState(false);
  const selected = parseLocalMonth(value);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          aria-label={ariaLabel}
          className={cn("w-full justify-start font-normal", !value && "text-muted-foreground", className)}
          disabled={disabled}
          id={id}
          type="button"
          variant="outline"
        >
          <CalendarIcon data-icon="inline-start" />
          {value || placeholder}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-auto p-0">
        <Calendar
          captionLayout="dropdown"
          labels={navigationLabels}
          locale={zhCN}
          mode="single"
          onSelect={(date) => {
            if (date) {
              onChange(formatLocalMonth(date));
              setOpen(false);
            }
          }}
          selected={selected}
        />
      </PopoverContent>
    </Popover>
  );
}

export { DatePicker, MonthPicker };
