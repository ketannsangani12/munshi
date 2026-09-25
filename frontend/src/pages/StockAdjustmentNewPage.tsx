import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/PageHeader";
import {
  toStockAdjustmentPayload,
  type StockAdjustmentFormValues,
} from "@/features/inventory/stock-adjustment-schema";
import {
  StockAdjustmentForm,
  type StockAdjustmentSubmitAction,
} from "@/features/inventory/StockAdjustmentForm";
import { toApiError } from "@/services/apiClient";
import { createStockAdjustment, recordStockAdjustment } from "@/services/stockAdjustmentService";

export default function StockAdjustmentNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const handleSubmit = async (
    values: StockAdjustmentFormValues,
    action: StockAdjustmentSubmitAction,
  ) => {
    // Creation errors (validation, etc.) propagate to StockAdjustmentForm's
    // own error banner — nothing has been persisted yet, so the form stays put.
    const adjustment = await createStockAdjustment(toStockAdjustmentPayload(values));
    void queryClient.invalidateQueries({ queryKey: ["stock-adjustments"] });

    if (action === "record") {
      try {
        await recordStockAdjustment(adjustment.id);
        toast.success("Stock adjustment created and recorded successfully.");
        void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      } catch (error) {
        // The draft itself was saved successfully — only recording failed —
        // so route to the new adjustment instead of stranding the user here.
        toast.error(`Saved as draft, but recording failed: ${toApiError(error).message}`);
      }
    } else {
      toast.success("Stock adjustment saved as draft.");
    }

    navigate(`/stock-adjustments/${adjustment.id}`);
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        title="New Stock Adjustment"
        description="Manually correct stock for a physical count, damage, loss, or found stock."
      />
      <StockAdjustmentForm onSubmit={handleSubmit} allowRecord />
    </div>
  );
}
