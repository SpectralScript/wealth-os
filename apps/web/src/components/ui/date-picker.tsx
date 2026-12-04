"use client";

import { CalendarIcon } from "lucide-react";
import { useState } from "react";
import { zhCN } from "react-day-picker/locale";

import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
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
  maxDate?: string;
  minDate?: string;
  onChange: (value: string) => void;
  value: string;
};

function DatePicker({
  "aria-label": ariaLabel,
  "aria-describedby": ariaDescribedBy,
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
  const maximum = maxDate ? parseLocalDate(maxDate) : undefined;
  const minimum = minDate ? parseLocalDate(minDate) : undefined;

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          aria-label={ariaLabel}
          aria-describedby={ariaDescribedBy}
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
          defaultMonth={selected}
          disabled={[...(minimum ? [{ before: minimum }] : []), ...(maximum ? [{ after: maximum }] : [])]}
          startMonth={minimum}
          labels={navigationLabels}
          locale={zhCN}
          mode="single"
          onSelect={(date) => {
            if (date) {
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
