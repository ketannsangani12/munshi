import { useRef, useState } from "react";
import {
  endOfMonth,
  endOfQuarter,
  endOfYear,
  format,
  isValid,
  parseISO,
  startOfMonth,
  startOfQuarter,
  startOfYear,
  subMonths,
} from "date-fns";
import { CalendarDays } from "lucide-react";
import type { DateRange } from "react-day-picker";

import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

type PeriodKey =
  | "TODAY"
  | "ALL"
  | "THIS_MONTH"
  | "LAST_MONTH"
  | "THIS_QUARTER"
  | "THIS_YEAR"
  | "THIS_FINANCIAL_YEAR"
  | "CUSTOM";

const iso = (date: Date) => format(date, "yyyy-MM-dd");

/** The Indian financial year containing ``today``: 1 April – 31 March. */
function financialYear(today: Date): [Date, Date] {
  const startYear = today.getMonth() >= 3 ? today.getFullYear() : today.getFullYear() - 1;
  return [new Date(startYear, 3, 1), new Date(startYear + 1, 2, 31)];
}

/** Each preset's [from, to] as ISO dates, computed fresh from today. */
function presetRanges(): Record<Exclude<PeriodKey, "ALL" | "CUSTOM">, [string, string]> {
  const today = new Date();
  const lastMonth = subMonths(today, 1);
  const [fyStart, fyEnd] = financialYear(today);
  return {
    TODAY: [iso(today), iso(today)],
    THIS_MONTH: [iso(startOfMonth(today)), iso(endOfMonth(today))],
    LAST_MONTH: [iso(startOfMonth(lastMonth)), iso(endOfMonth(lastMonth))],
    THIS_QUARTER: [iso(startOfQuarter(today)), iso(endOfQuarter(today))],
    THIS_YEAR: [iso(startOfYear(today)), iso(endOfYear(today))],
    THIS_FINANCIAL_YEAR: [iso(fyStart), iso(fyEnd)],
  };
}

/** Which preset the current dates are — derived, so it can never disagree with them. */
function currentPeriod(fromDate: string, toDate: string): PeriodKey {
  if (!fromDate && !toDate) return "ALL";
  const match = Object.entries(presetRanges()).find(
    ([, [from, to]]) => from === fromDate && to === toDate,
  );
  return (match?.[0] as PeriodKey | undefined) ?? "CUSTOM";
}

function displayDate(value: string): string {
  const date = value ? parseISO(value) : null;
  return date && isValid(date) ? format(date, "dd/MM/yyyy") : "—";
}

interface PeriodFilterProps {
  fromDate: string;
  toDate: string;
  /** The "everything" option's label, e.g. "All Sale Invoices". */
  allLabel: string;
  onChange: (fromDate: string, toDate: string) => void;
}

/**
 * "Filter by: [period ▾] | 📅 dd/mm/yyyy To dd/mm/yyyy" — one control for a
 * date range, shared by the reports and the document list pages. Picking a preset sets both dates; Custom (or clicking
 * the dates) opens a two-month range calendar, applied with Apply.
 */
export function PeriodFilter({ fromDate, toDate, allLabel, onChange }: PeriodFilterProps) {
  const period = currentPeriod(fromDate, toDate);
  const [calendarOpen, setCalendarOpen] = useState(false);
  const [draft, setDraft] = useState<DateRange | undefined>();
  // "Custom" opens the calendar only once the dropdown has finished closing:
  // opened any sooner, the dropdown handing focus back to its trigger counts
  // as an outside interaction and dismisses the calendar immediately.
  const customPending = useRef(false);

  const openCalendar = () => {
    const from = fromDate ? parseISO(fromDate) : undefined;
    const to = toDate ? parseISO(toDate) : undefined;
    setDraft(from || to ? { from, to } : undefined);
    setCalendarOpen(true);
  };

  const choosePeriod = (next: PeriodKey) => {
    if (next === "ALL") onChange("", "");
    else if (next === "CUSTOM") customPending.current = true;
    else onChange(...presetRanges()[next]);
  };

  const applyDraft = () => {
    if (!draft?.from) return;
    onChange(iso(draft.from), iso(draft.to ?? draft.from));
    setCalendarOpen(false);
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-muted-foreground text-sm font-medium">Filter by :</span>
      <div className="bg-primary/10 flex shrink-0 items-center rounded-full whitespace-nowrap">
        <Select value={period} onValueChange={(value) => choosePeriod(value as PeriodKey)}>
          <SelectTrigger
            aria-label="Period"
            className="h-9 w-auto gap-2 rounded-full border-0 bg-transparent pr-3 pl-4 font-medium shadow-none focus-visible:ring-0"
          >
            <SelectValue />
          </SelectTrigger>
          <SelectContent
            onCloseAutoFocus={(event) => {
              if (!customPending.current) return;
              customPending.current = false;
              event.preventDefault();
              openCalendar();
            }}
          >
            <SelectItem value="TODAY">Today</SelectItem>
            <SelectItem value="ALL">{allLabel}</SelectItem>
            <SelectItem value="THIS_MONTH">This Month</SelectItem>
            <SelectItem value="LAST_MONTH">Last Month</SelectItem>
            <SelectItem value="THIS_QUARTER">This Quarter</SelectItem>
            <SelectItem value="THIS_YEAR">This Year</SelectItem>
            <SelectItem value="THIS_FINANCIAL_YEAR">This Financial Year</SelectItem>
            <SelectItem value="CUSTOM">Custom</SelectItem>
          </SelectContent>
        </Select>

        <span aria-hidden className="bg-primary/25 h-6 w-px" />

        <Popover
          open={calendarOpen}
          onOpenChange={(open) => (open ? openCalendar() : setCalendarOpen(false))}
        >
          <PopoverTrigger asChild>
            <button
              type="button"
              aria-label="Choose dates"
              className="hover:bg-primary/10 flex h-9 items-center gap-2 rounded-full pr-4 pl-3 text-sm font-medium tabular-nums transition-colors"
            >
              <CalendarDays className="text-muted-foreground size-4" />
              {period === "ALL" ? (
                <span>All dates</span>
              ) : (
                <span>
                  {displayDate(fromDate)} <span className="text-muted-foreground px-1">To</span>{" "}
                  {displayDate(toDate)}
                </span>
              )}
            </button>
          </PopoverTrigger>
          <PopoverContent className="w-auto p-0" align="start">
            <Calendar
              mode="range"
              numberOfMonths={2}
              // Solid ends, tinted middle — so the range's start and end stand out.
              classNames={{
                selected: "",
                range_middle:
                  "[&>button]:bg-primary/15 [&>button]:text-foreground [&>button]:rounded-none",
              }}
              selected={draft}
              onSelect={setDraft}
              defaultMonth={draft?.from ?? subMonths(new Date(), 1)}
            />
            <div className="flex items-center justify-between gap-3 border-t p-3">
              <span className="text-muted-foreground text-sm tabular-nums">
                {draft?.from
                  ? `${format(draft.from, "dd/MM/yyyy")} To ${format(draft.to ?? draft.from, "dd/MM/yyyy")}`
                  : "Pick a start and end date"}
              </span>
              <div className="flex gap-2">
                <Button variant="ghost" size="sm" onClick={() => setCalendarOpen(false)}>
                  Cancel
                </Button>
                <Button size="sm" disabled={!draft?.from} onClick={applyDraft}>
                  Apply
                </Button>
              </div>
            </div>
          </PopoverContent>
        </Popover>
      </div>
    </div>
  );
}
