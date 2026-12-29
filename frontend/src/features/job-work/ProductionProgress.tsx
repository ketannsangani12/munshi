import { Badge } from "@/components/ui/badge";
import { formatReportValue } from "@/features/reports/report-format";
import type { JobWorkEntry } from "@/types/jobWorkEntry";

export function ProductionProgress({ entry }: { entry: JobWorkEntry }) {
  const percent = Number(entry.production_completion_percentage);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm tabular-nums">
          <span className="font-semibold">
            {formatReportValue("quantity", entry.completed_quantity)}
          </span>{" "}
          of {formatReportValue("quantity", entry.received_quantity)} {entry.unit_name} completed
        </p>
        <Badge variant={percent === 100 ? "success" : "secondary"}>{percent}%</Badge>
      </div>
      <progress
        aria-label="Production completion progress"
        value={percent}
        max={100}
        className="bg-muted [&::-moz-progress-bar]:bg-primary [&::-webkit-progress-bar]:bg-muted [&::-webkit-progress-value]:bg-primary block h-2 w-full appearance-none overflow-hidden rounded-full [&::-moz-progress-bar]:rounded-full [&::-webkit-progress-value]:rounded-full"
      />
    </div>
  );
}
