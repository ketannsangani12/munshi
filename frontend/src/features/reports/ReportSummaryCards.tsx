import { Fragment } from "react";

import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { ReportSummaryField } from "@/types/report";

import { formatReportValue } from "./report-format";

const TONE_CLASSES = {
  positive: "text-success",
  negative: "text-destructive",
  muted: "text-muted-foreground",
};

interface ReportSummaryCardsProps {
  fields: ReportSummaryField[];
  summary: Record<string, string | number | null>;
}

/** The summary card row — figures cover every matching record, not the visible page. */
export function ReportSummaryCards({ fields, summary }: ReportSummaryCardsProps) {
  // A card with a breakdown is the report's headline figure: tinted, sized to
  // its content so the breakdown stays on one line, and shown first.
  const featured = fields.filter((field) => field.details.length > 0);
  const plain = fields.filter((field) => field.details.length === 0);

  return (
    <div className="space-y-3">
      {featured.length > 0 && (
        <div className="flex flex-wrap gap-3">
          {featured.map((field) => (
            <Card
              key={field.key}
              className="w-full border-violet-200 bg-violet-50/70 sm:w-fit sm:min-w-72 dark:border-violet-500/30 dark:bg-violet-500/10"
            >
              <CardContent className="p-4">
                <p className="text-muted-foreground text-xs">{field.label}</p>
                <SummaryValue field={field} value={summary[field.key]} className="text-2xl" />
                <p className="text-muted-foreground mt-3 flex flex-col gap-1 text-sm sm:flex-row sm:flex-wrap sm:items-center sm:gap-x-3">
                  {field.details.map((detail, index) => (
                    <Fragment key={detail.key}>
                      {index > 0 && (
                        <span aria-hidden className="bg-border hidden h-4 w-px sm:block" />
                      )}
                      <span className="whitespace-nowrap">
                        {detail.label}:{" "}
                        <span className="text-foreground font-medium tabular-nums">
                          {formatReportValue(detail.kind, summary[detail.key])}
                        </span>
                      </span>
                    </Fragment>
                  ))}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {plain.length > 0 && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
          {plain.map((field) => (
            <Card key={field.key}>
              <CardContent className="p-4">
                <p className="text-muted-foreground text-xs">{field.label}</p>
                <SummaryValue field={field} value={summary[field.key]} className="text-lg" />
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

function SummaryValue({
  field,
  value,
  className,
}: {
  field: ReportSummaryField;
  value: string | number | null | undefined;
  className: string;
}) {
  return (
    <p
      className={cn(
        "mt-1 font-semibold tabular-nums",
        className,
        // Zero is never coloured — a red "₹0.00" reads as a problem.
        field.tone && Number(value) !== 0 && TONE_CLASSES[field.tone],
      )}
    >
      {formatReportValue(field.kind, value)}
    </p>
  );
}
