import { Badge } from "@/components/ui/badge";
import { CREDIT_NOTE_STATUS_LABELS, type CreditNoteStatus } from "@/types/creditNote";

const VARIANT_BY_STATUS: Record<
  CreditNoteStatus,
  "default" | "secondary" | "outline" | "success" | "warning" | "destructive"
> = {
  DRAFT: "secondary",
  RECORDED: "warning",
  PARTIALLY_ADJUSTED: "warning",
  FULLY_ADJUSTED: "success",
  CANCELLED: "destructive",
};

export function CreditNoteStatusBadge({ status }: { status: CreditNoteStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{CREDIT_NOTE_STATUS_LABELS[status]}</Badge>;
}

/** Subtle full-row background tint for the credit note list, keyed to the same status semantics as the badge above. */
export const CREDIT_NOTE_ROW_TINT_BY_STATUS: Record<CreditNoteStatus, string> = {
  DRAFT: "",
  RECORDED: "bg-warning/10 hover:bg-warning/20",
  PARTIALLY_ADJUSTED: "bg-warning/10 hover:bg-warning/20",
  FULLY_ADJUSTED: "bg-success/10 hover:bg-success/20",
  CANCELLED: "bg-muted/40 hover:bg-muted/60",
};
