import { useState } from "react";
import { CalendarIcon } from "lucide-react";
import { format, isValid, parseISO } from "date-fns";

import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

interface DatePickerProps {
  /** ISO date ("yyyy-MM-dd"), matching the backend's DateField serialization. */
  value: string;
  /** Called with the picked date as an ISO string, or "" if cleared. */
  onChange: (value: string) => void;
  placeholder?: string;
  min?: string;
  max?: string;
  disabled?: boolean;
  id?: string;
  /** Same convention as native inputs' aria-invalid, for the shared FieldError pattern. */
  "aria-invalid"?: boolean;
  "aria-label"?: string;
  "aria-describedby"?: string;
  className?: string;
}

/**
 * A calendar-popover date picker that reads/writes plain ISO date strings,
 * so it drops into forms wherever a native `<input type="date">` was used
 * (react-hook-form's `register`) without changing the surrounding value
 * type. Prefer this over the native input for anything user-facing — it's
 * the same look on every browser/OS, unlike native date inputs.
 */
export function DatePicker({
  value,
  onChange,
  placeholder = "Pick a date...",
  min,
  max,
  disabled = false,
  id,
  className,
  "aria-invalid": ariaInvalid,
  "aria-label": ariaLabel,
  "aria-describedby": ariaDescribedBy,
}: DatePickerProps) {
  const [open, setOpen] = useState(false);

  const selectedDate = value ? parseISO(value) : undefined;
  const isValidDate = selectedDate && isValid(selectedDate);
  const minDate = min ? parseISO(min) : undefined;
  const maxDate = max ? parseISO(max) : undefined;
  const disabledDays = [
    ...(minDate ? [{ before: minDate }] : []),
    ...(maxDate ? [{ after: maxDate }] : []),
  ];

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          id={id}
          type="button"
          variant="outline"
          disabled={disabled}
          aria-invalid={ariaInvalid}
          aria-label={ariaLabel}
          aria-describedby={ariaDescribedBy}
          className={cn("w-full justify-start font-normal", className)}
        >
          <CalendarIcon className="text-muted-foreground size-4" />
          <span className={cn(!isValidDate && "text-muted-foreground")}>
            {isValidDate ? format(selectedDate, "d MMM yyyy") : placeholder}
          </span>
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-auto p-0" align="start">
        <Calendar
          mode="single"
          selected={isValidDate ? selectedDate : undefined}
          defaultMonth={isValidDate ? selectedDate : (maxDate ?? new Date())}
          startMonth={minDate ?? new Date(new Date().getFullYear() - 100, 0)}
          endMonth={maxDate ?? new Date(new Date().getFullYear() + 10, 11)}
          disabled={disabledDays}
          onSelect={(date) => {
            onChange(date ? format(date, "yyyy-MM-dd") : "");
            setOpen(false);
          }}
        />
      </PopoverContent>
    </Popover>
  );
}
