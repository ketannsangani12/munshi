import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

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
import { createPurchaseBill, finalizePurchaseBill } from "@/services/purchaseBillService";

export default function PurchaseBillNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const handleSubmit = async (values: PurchaseBillFormValues, action: PurchaseBillSubmitAction) => {
    // Creation errors (validation, etc.) propagate to PurchaseBillForm's own
    // error banner — nothing has been persisted yet, so the form stays put.
    const bill = await createPurchaseBill(toPurchaseBillPayload(values));
    void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });

    if (action === "finalize") {
      try {
        await finalizePurchaseBill(bill.id);
        toast.success("Bill created and finalized successfully.");
      } catch (error) {
        // The draft itself was saved successfully — only finalize failed —
        // so route to the new bill instead of stranding the user here.
        toast.error(`Saved as draft, but finalizing failed: ${toApiError(error).message}`);
      }
    } else {
      toast.success("Bill saved as draft.");
    }

    navigate(`/purchases/bills/${bill.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader title="New Purchase Bill" description="Record a new bill from a supplier." />
      <PurchaseBillForm onSubmit={handleSubmit} allowFinalize />
    </div>
  );
}
