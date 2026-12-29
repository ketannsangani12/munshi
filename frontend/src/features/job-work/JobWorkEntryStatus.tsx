import { Badge } from "@/components/ui/badge";
import { statusVariant } from "@/features/reports/report-format";
import { JOB_WORK_STATUS_LABELS, type JobWorkEntryStatus } from "@/types/jobWorkEntry";

export function JobWorkEntryStatusBadge({ status }: { status: JobWorkEntryStatus }) {
  return <Badge variant={statusVariant(status)}>{JOB_WORK_STATUS_LABELS[status]}</Badge>;
}
