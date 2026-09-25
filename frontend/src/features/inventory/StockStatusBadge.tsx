import { Badge } from "@/components/ui/badge";
import { STOCK_STATUS_LABELS, type StockStatus } from "@/types/inventory";

const VARIANT_BY_STATUS: Record<StockStatus, "success" | "warning" | "destructive"> = {
  IN_STOCK: "success",
  LOW_STOCK: "warning",
  OUT_OF_STOCK: "destructive",
};

export function StockStatusBadge({ status }: { status: StockStatus }) {
  return <Badge variant={VARIANT_BY_STATUS[status]}>{STOCK_STATUS_LABELS[status]}</Badge>;
}

/** Subtle full-row background tint for the Inventory list, keyed to the same status semantics as the badge above. */
export const STOCK_ROW_TINT_BY_STATUS: Record<StockStatus, string> = {
  IN_STOCK: "",
  LOW_STOCK: "bg-warning/10 hover:bg-warning/20",
  OUT_OF_STOCK: "bg-destructive/10 hover:bg-destructive/20",
};
