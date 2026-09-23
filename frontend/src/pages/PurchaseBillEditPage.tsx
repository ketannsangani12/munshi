import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import {
  toPurchaseBillPayload,
  type PurchaseBillFormValues,
} from "@/features/purchases/purchase-bill-schema";
import {
  PurchaseBillForm,
  type PurchaseBillSubmitAction,
} from "@/features/purchases/PurchaseBillForm";
import { toApiError } from "@/services/apiClient";
import {
  finalizePurchaseBill,
  getPurchaseBill,
  updatePurchaseBill,
} from "@/services/purchaseBillService";
import type { PurchaseBill } from "@/types/purchaseBill";

function billToFormValues(bill: PurchaseBill): PurchaseBillFormValues {
  return {
    party: bill.party.id,
    bill_date: bill.bill_date,
    due_date: bill.due_date,
    payment_term: bill.payment_term ?? 0,
    tax_mode: bill.tax_mode,
    discount_type: bill.discount_type,
    discount_value: Number(bill.discount_value),
    notes: bill.notes,
    terms_and_conditions: bill.terms_and_conditions,
    items: bill.items.map((line) => ({
      item: line.item,
      item_name: line.item_name,
      item_code: line.item_code,
      unit_name: line.unit_name,
      hsn_sac: line.hsn_sac,
      description: line.description,
      quantity: Number(line.quantity),
      rate: Number(line.rate),
      discount_type: line.discount_type,
      discount_value: Number(line.discount_value),
      gst_rate: Number(line.gst_rate),
    })),
  };
}

export default function PurchaseBillEditPage() {
  const { id } = useParams<{ id: string }>();
  const billId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const {
    data: bill,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["purchase-bills", "detail", billId],
    queryFn: () => getPurchaseBill(billId),
    enabled: Number.isFinite(billId),
  });

  if (!Number.isFinite(billId)) {
    return <Navigate to="/purchases/bills" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading bill..." />;
  }

  if (isError || !bill) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  // Finalized/cancelled bills are not freely editable — bounce to the
  // read-only detail view instead (it offers Duplicate/Cancel as needed).
  if (bill.status !== "DRAFT") {
    return <Navigate to={`/purchases/bills/${bill.id}`} replace />;
  }

  const handleSubmit = async (values: PurchaseBillFormValues, action: PurchaseBillSubmitAction) => {
    const updated = await updatePurchaseBill(billId, toPurchaseBillPayload(values));
    void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });

    if (action === "finalize") {
      try {
        await finalizePurchaseBill(updated.id);
        toast.success("Bill updated and finalized successfully.");
      } catch (finalizeError) {
        toast.error(`Saved as draft, but finalizing failed: ${toApiError(finalizeError).message}`);
      }
    } else {
      toast.success("Bill updated successfully.");
    }

    navigate(`/purchases/bills/${updated.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Edit Purchase Bill"
        description={`Update draft bill ${bill.bill_number}.`}
      />
      <PurchaseBillForm
        defaultValues={billToFormValues(bill)}
        onSubmit={handleSubmit}
        allowFinalize
      />
    </div>
  );
}
