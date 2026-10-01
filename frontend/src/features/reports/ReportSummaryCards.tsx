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
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
      {fields.map((field) => (
        <Card key={field.key}>
          <CardContent className="p-4">
            <p className="text-muted-foreground text-xs">{field.label}</p>
            <p
              className={cn(
                "mt-1 text-lg font-semibold tabular-nums",
                // Zero is never coloured — a red "₹0.00" reads as a problem.
                field.tone && Number(summary[field.key]) !== 0 && TONE_CLASSES[field.tone],
              )}
            >
              {formatReportValue(field.kind, summary[field.key])}
            </p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
