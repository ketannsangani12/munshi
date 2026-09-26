import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import {
  toPaymentOutPayload,
  type PaymentOutFormValues,
} from "@/features/payments/payment-out-schema";
import { PaymentOutForm, type PaymentOutSubmitAction } from "@/features/payments/PaymentOutForm";
import { toApiError } from "@/services/apiClient";
import { getPaymentOut, payPaymentOut, updatePaymentOut } from "@/services/paymentOutService";
import type { PaymentOut } from "@/types/payment";

function paymentToFormValues(payment: PaymentOut): PaymentOutFormValues {
  return {
    party: payment.party.id,
    payment_date: payment.payment_date,
    payment_mode: payment.payment_mode,
    bank_account: payment.bank_account?.id ?? 0,
    amount: Number(payment.amount),
    reference_number: payment.reference_number,
    notes: payment.notes,
    allocations: payment.allocations.map((row) => ({
      purchase_bill: row.purchase_bill.id,
      bill_number: row.purchase_bill.bill_number,
      bill_date: row.purchase_bill.bill_date,
      due_date: row.purchase_bill.due_date,
      total_amount: Number(row.purchase_bill.total_amount),
      paid_amount: 0,
      balance_amount: Number(row.amount),
      amount: Number(row.amount),
    })),
  };
}

export default function PaymentOutEditPage() {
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
    queryKey: ["payments-out", "detail", paymentId],
    queryFn: () => getPaymentOut(paymentId),
    enabled: Number.isFinite(paymentId),
  });

  if (!Number.isFinite(paymentId)) {
    return <Navigate to="/payments/out" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading payment..." />;
  }

  if (isError || !payment) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  // Paid/cancelled payments are not freely editable — bounce to the
  // read-only detail view instead.
  if (payment.status !== "DRAFT") {
    return <Navigate to={`/payments/out/${payment.id}`} replace />;
  }

  const handleSubmit = async (values: PaymentOutFormValues, action: PaymentOutSubmitAction) => {
    const updated = await updatePaymentOut(paymentId, toPaymentOutPayload(values));
    void queryClient.invalidateQueries({ queryKey: ["payments-out"] });

    if (action === "pay") {
      try {
        await payPaymentOut(updated.id);
        toast.success("Payment updated and paid successfully.");
        void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });
      } catch (payError) {
        toast.error(`Saved as draft, but paying failed: ${toApiError(payError).message}`);
      }
    } else {
      toast.success("Payment updated successfully.");
    }

    navigate(`/payments/out/${updated.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Edit Payment"
        description={`Update draft payment ${payment.payment_number}.`}
      />
      <PaymentOutForm
        defaultValues={paymentToFormValues(payment)}
        onSubmit={handleSubmit}
        allowPay
      />
    </div>
  );
}
