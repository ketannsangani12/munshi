import { Badge } from "@/components/ui/badge";
import { AGING_BUCKET_LABELS, type AgingBucket } from "@/types/receivablePayable";

const VARIANT_BY_BUCKET: Record<AgingBucket, "secondary" | "warning" | "destructive"> = {
  NOT_DUE: "secondary",
  DUE_TODAY: "warning",
  OVERDUE_1_30: "warning",
  OVERDUE_31_60: "destructive",
  OVERDUE_61_90: "destructive",
  OVERDUE_91_180: "destructive",
  OVERDUE_180_PLUS: "destructive",
};

export function AgingBucketBadge({ bucket }: { bucket: AgingBucket }) {
  return <Badge variant={VARIANT_BY_BUCKET[bucket]}>{AGING_BUCKET_LABELS[bucket]}</Badge>;
}

/** Subtle full-row background tint keyed to the same severity as the badge above. */
export const AGING_ROW_TINT_BY_BUCKET: Record<AgingBucket, string> = {
  NOT_DUE: "",
  DUE_TODAY: "bg-warning/10 hover:bg-warning/20",
  OVERDUE_1_30: "bg-warning/10 hover:bg-warning/20",
  OVERDUE_31_60: "bg-destructive/10 hover:bg-destructive/20",
  OVERDUE_61_90: "bg-destructive/10 hover:bg-destructive/20",
  OVERDUE_91_180: "bg-destructive/10 hover:bg-destructive/20",
  OVERDUE_180_PLUS: "bg-destructive/10 hover:bg-destructive/20",
};
