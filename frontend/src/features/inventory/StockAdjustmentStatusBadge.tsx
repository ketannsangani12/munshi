import { Badge } from "@/components/ui/badge";
import { STOCK_ADJUSTMENT_STATUS_LABELS, type StockAdjustmentStatus } from "@/types/inventory";

const VARIANT_BY_STATUS: Record<StockAdjustmentStatus, "secondary" | "success" | "destructive"> = {
  DRAFT: "secondary",
  RECORDED: "success",
  CANCELLED: "destructive",
};

export function StockAdjustmentStatusBadge({ status }: { status: StockAdjustmentStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{STOCK_ADJUSTMENT_STATUS_LABELS[status]}</Badge>;
}

/** Subtle full-row background tint for the Stock Adjustments list, keyed to the same status semantics as the badge above. */
export const STOCK_ADJUSTMENT_ROW_TINT_BY_STATUS: Record<StockAdjustmentStatus, string> = {
  DRAFT: "",
  RECORDED: "bg-success/10 hover:bg-success/20",
  CANCELLED: "bg-muted/40 hover:bg-muted/60",
};
