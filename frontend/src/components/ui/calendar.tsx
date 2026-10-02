import { ChevronLeft, ChevronRight } from "lucide-react";
import { DayPicker, type DayPickerProps } from "react-day-picker";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type CalendarProps = DayPickerProps;

/**
 * Styled wrapper around react-day-picker, matching the app's Button/Input
 * tokens (see index.css) so it looks native to the rest of the UI rather
 * than a bolted-on third-party widget. Used by DatePicker — most feature
 * code should reach for that instead of this directly.
 */
function Calendar({ className, classNames, showOutsideDays = true, ...props }: CalendarProps) {
  return (
    <DayPicker
      showOutsideDays={showOutsideDays}
      className={cn("p-3", className)}
      classNames={{
        months: "flex flex-col sm:flex-row gap-2",
        month: "flex flex-col gap-3",
        month_caption: "flex justify-center items-center h-9 relative",
        caption_label: "text-sm font-medium",
        nav: "flex items-center justify-between absolute inset-x-1 top-0 h-9 z-10",
        button_previous: cn(
          buttonVariants({ variant: "outline", size: "icon" }),
          "size-7 bg-transparent p-0 opacity-70 hover:opacity-100",
        ),
        button_next: cn(
          buttonVariants({ variant: "outline", size: "icon" }),
          "size-7 bg-transparent p-0 opacity-70 hover:opacity-100",
        ),
        month_grid: "w-full border-collapse mt-2",
        weekdays: "flex",
        weekday: "text-muted-foreground w-9 text-xs font-medium",
        week: "flex w-full mt-1",
        day: "size-9 p-0 text-center text-sm relative [&:has([data-selected])]:rounded-md",
        day_button: cn(
          "size-9 rounded-md p-0 font-normal transition-colors",
          "hover:bg-accent hover:text-accent-foreground",
          "focus-visible:ring-ring focus-visible:outline-none focus-visible:ring-2",
        ),
        today: "[&>button]:border [&>button]:border-primary [&>button]:font-semibold",
        selected:
          "[&>button]:bg-primary [&>button]:text-primary-foreground [&>button]:hover:bg-primary [&>button]:hover:text-primary-foreground",
        outside: "text-muted-foreground opacity-50 aria-selected:opacity-100",
        disabled: "text-muted-foreground opacity-40",
        range_start: "[&>button]:bg-primary [&>button]:text-primary-foreground",
        range_middle:
          "[&>button]:bg-accent [&>button]:text-accent-foreground [&>button]:rounded-none",
        range_end: "[&>button]:bg-primary [&>button]:text-primary-foreground",
        hidden: "invisible",
        // Merged here, not via the {...props} spread below, so a caller can
        // override individual keys without wiping out the rest.
        ...classNames,
      }}
      components={{
        Chevron: ({ orientation }) =>
          orientation === "left" ? (
            <ChevronLeft className="size-4" />
          ) : (
            <ChevronRight className="size-4" />
          ),
      }}
      {...props}
    />
  );
}

export { Calendar };
