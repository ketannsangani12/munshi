import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/PageHeader";
import {
  toPaymentOutPayload,
  type PaymentOutFormValues,
} from "@/features/payments/payment-out-schema";
import { PaymentOutForm, type PaymentOutSubmitAction } from "@/features/payments/PaymentOutForm";
import { toApiError } from "@/services/apiClient";
import { createPaymentOut, payPaymentOut } from "@/services/paymentOutService";

export default function PaymentOutNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const handleSubmit = async (values: PaymentOutFormValues, action: PaymentOutSubmitAction) => {
    // Creation errors propagate to PaymentOutForm's own error banner —
    // nothing has been persisted yet, so the form stays put.
    const payment = await createPaymentOut(toPaymentOutPayload(values));
    void queryClient.invalidateQueries({ queryKey: ["payments-out"] });

    if (action === "pay") {
      try {
        await payPaymentOut(payment.id);
        toast.success("Payment recorded and paid successfully.");
        void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });
      } catch (error) {
        // The draft itself was saved successfully — only paying failed —
        // so route to the new payment instead of stranding the user here.
        toast.error(`Saved as draft, but paying failed: ${toApiError(error).message}`);
      }
    } else {
      toast.success("Payment saved as draft.");
    }

    navigate(`/payments/out/${payment.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader title="Record Payment" description="Record a payment made to a supplier." />
      <PaymentOutForm onSubmit={handleSubmit} allowPay />
    </div>
  );
}
