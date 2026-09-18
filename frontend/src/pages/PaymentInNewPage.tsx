import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/PageHeader";
import { toPaymentPayload, type PaymentFormValues } from "@/features/payments/payment-schema";
import { PaymentForm, type PaymentSubmitAction } from "@/features/payments/PaymentForm";
import { toApiError } from "@/services/apiClient";
import { createPaymentIn, receivePaymentIn } from "@/services/paymentInService";

export default function PaymentInNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const handleSubmit = async (values: PaymentFormValues, action: PaymentSubmitAction) => {
    // Creation errors propagate to PaymentForm's own error banner — nothing
    // has been persisted yet, so the form stays put.
    const payment = await createPaymentIn(toPaymentPayload(values));
    void queryClient.invalidateQueries({ queryKey: ["payments-in"] });

    if (action === "receive") {
      try {
        await receivePaymentIn(payment.id);
        toast.success("Payment recorded and received successfully.");
        void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
      } catch (error) {
        // The draft itself was saved successfully — only receiving failed —
        // so route to the new payment instead of stranding the user here.
        toast.error(`Saved as draft, but receiving failed: ${toApiError(error).message}`);
      }
    } else {
      toast.success("Payment saved as draft.");
    }

    navigate(`/payments/in/${payment.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader title="Record Payment" description="Record a payment received from a customer." />
      <PaymentForm onSubmit={handleSubmit} allowReceive />
    </div>
  );
}
