import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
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
import {
  getStockAdjustment,
  recordStockAdjustment,
  updateStockAdjustment,
} from "@/services/stockAdjustmentService";
import type { StockAdjustment } from "@/types/inventory";

function stockAdjustmentToFormValues(adjustment: StockAdjustment): StockAdjustmentFormValues {
  return {
    adjustment_date: adjustment.adjustment_date,
    reason: adjustment.reason,
    notes: adjustment.notes,
    items: adjustment.items.map((line) => ({
      item: line.item,
      item_name: line.item_name,
      item_code: line.item_code,
      unit_name: line.unit_name,
      adjustment_type: line.adjustment_type,
      quantity: Number(line.quantity),
      notes: line.notes,
    })),
  };
}

export default function StockAdjustmentEditPage() {
  const { id } = useParams<{ id: string }>();
  const adjustmentId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const {
    data: adjustment,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["stock-adjustments", "detail", adjustmentId],
    queryFn: () => getStockAdjustment(adjustmentId),
    enabled: Number.isFinite(adjustmentId),
  });

  if (!Number.isFinite(adjustmentId)) {
    return <Navigate to="/stock-adjustments" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading stock adjustment..." />;
  }

  if (isError || !adjustment) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  // Recorded/cancelled adjustments are not freely editable — bounce to the
  // read-only detail view instead (it offers Cancel).
  if (adjustment.status !== "DRAFT") {
    return <Navigate to={`/stock-adjustments/${adjustment.id}`} replace />;
  }

  const handleSubmit = async (
    values: StockAdjustmentFormValues,
    action: StockAdjustmentSubmitAction,
  ) => {
    const updated = await updateStockAdjustment(adjustmentId, toStockAdjustmentPayload(values));
    void queryClient.invalidateQueries({ queryKey: ["stock-adjustments"] });

    if (action === "record") {
      try {
        await recordStockAdjustment(updated.id);
        toast.success("Stock adjustment updated and recorded successfully.");
        void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      } catch (recordError) {
        toast.error(`Saved as draft, but recording failed: ${toApiError(recordError).message}`);
      }
    } else {
      toast.success("Stock adjustment updated successfully.");
    }

    navigate(`/stock-adjustments/${updated.id}`);
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        title="Edit Stock Adjustment"
        description={`Update draft stock adjustment ${adjustment.adjustment_number}.`}
      />
      <StockAdjustmentForm
        defaultValues={stockAdjustmentToFormValues(adjustment)}
        onSubmit={handleSubmit}
        allowRecord
      />
    </div>
  );
}
