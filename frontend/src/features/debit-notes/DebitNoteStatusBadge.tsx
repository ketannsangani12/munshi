import { Badge } from "@/components/ui/badge";
import { DEBIT_NOTE_STATUS_LABELS, type DebitNoteStatus } from "@/types/debitNote";

const VARIANT_BY_STATUS: Record<
  DebitNoteStatus,
  "default" | "secondary" | "outline" | "success" | "warning" | "destructive"
> = {
  DRAFT: "secondary",
  RECORDED: "warning",
  PARTIALLY_ADJUSTED: "warning",
  FULLY_ADJUSTED: "success",
  CANCELLED: "destructive",
};

export function DebitNoteStatusBadge({ status }: { status: DebitNoteStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{DEBIT_NOTE_STATUS_LABELS[status]}</Badge>;
}

/** Subtle full-row background tint for the debit note list, keyed to the same status semantics as the badge above. */
export const DEBIT_NOTE_ROW_TINT_BY_STATUS: Record<DebitNoteStatus, string> = {
  DRAFT: "",
  RECORDED: "bg-warning/10 hover:bg-warning/20",
  PARTIALLY_ADJUSTED: "bg-warning/10 hover:bg-warning/20",
  FULLY_ADJUSTED: "bg-success/10 hover:bg-success/20",
  CANCELLED: "bg-muted/40 hover:bg-muted/60",
};
