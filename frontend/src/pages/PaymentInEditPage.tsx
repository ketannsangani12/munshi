import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { toPaymentPayload, type PaymentFormValues } from "@/features/payments/payment-schema";
import { PaymentForm, type PaymentSubmitAction } from "@/features/payments/PaymentForm";
import { toApiError } from "@/services/apiClient";
import { getPaymentIn, receivePaymentIn, updatePaymentIn } from "@/services/paymentInService";
import type { PaymentIn } from "@/types/payment";

function paymentToFormValues(payment: PaymentIn): PaymentFormValues {
  return {
    party: payment.party.id,
    payment_date: payment.payment_date,
    payment_mode: payment.payment_mode,
    bank_account: payment.bank_account?.id ?? 0,
    amount: Number(payment.amount),
    reference_number: payment.reference_number,
    notes: payment.notes,
    allocations: payment.allocations.map((row) => ({
      invoice: row.invoice.id,
      invoice_number: row.invoice.invoice_number,
      invoice_date: row.invoice.invoice_date,
      due_date: row.invoice.due_date,
      grand_total: Number(row.invoice.grand_total),
      paid_amount: 0,
      balance_amount: Number(row.amount),
      amount: Number(row.amount),
    })),
  };
}

export default function PaymentInEditPage() {
  const { id } = useParams<{ id: string }>();
  const paymentId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const {
    data: payment,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["payments-in", "detail", paymentId],
    queryFn: () => getPaymentIn(paymentId),
    enabled: Number.isFinite(paymentId),
  });

  if (!Number.isFinite(paymentId)) {
    return <Navigate to="/payments/in" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading payment..." />;
  }

  if (isError || !payment) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  // Received/cancelled payments are not freely editable — bounce to the
  // read-only detail view instead.
  if (payment.status !== "DRAFT") {
    return <Navigate to={`/payments/in/${payment.id}`} replace />;
  }

  const handleSubmit = async (values: PaymentFormValues, action: PaymentSubmitAction) => {
    const updated = await updatePaymentIn(paymentId, toPaymentPayload(values));
    void queryClient.invalidateQueries({ queryKey: ["payments-in"] });

    if (action === "receive") {
      try {
        await receivePaymentIn(updated.id);
        toast.success("Payment updated and received successfully.");
        void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
      } catch (receiveError) {
        toast.error(`Saved as draft, but receiving failed: ${toApiError(receiveError).message}`);
      }
    } else {
      toast.success("Payment updated successfully.");
    }

    navigate(`/payments/in/${updated.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Edit Payment"
        description={`Update draft payment ${payment.payment_number}.`}
      />
      <PaymentForm
        defaultValues={paymentToFormValues(payment)}
        onSubmit={handleSubmit}
        allowReceive
        partyLabel={payment.party.name}
      />
    </div>
  );
}
