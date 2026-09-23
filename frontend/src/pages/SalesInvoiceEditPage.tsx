import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { toInvoicePayload, type InvoiceFormValues } from "@/features/sales/invoice-schema";
import { InvoiceForm, type InvoiceSubmitAction } from "@/features/sales/InvoiceForm";
import { toApiError } from "@/services/apiClient";
import { finalizeInvoice, getInvoice, updateInvoice } from "@/services/salesInvoiceService";
import type { SalesInvoice } from "@/types/sales";

function invoiceToFormValues(invoice: SalesInvoice): InvoiceFormValues {
  return {
    party: invoice.party.id,
    invoice_date: invoice.invoice_date,
    due_date: invoice.due_date,
    payment_term: invoice.payment_term ?? 0,
    tax_mode: invoice.tax_mode,
    discount_type: invoice.discount_type,
    discount_value: Number(invoice.discount_value),
    notes: invoice.notes,
    terms_and_conditions: invoice.terms_and_conditions,
    items: invoice.items.map((line) => ({
      item: line.item,
      item_name: line.item_name,
      item_code: line.item_code,
      unit: line.unit,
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

export default function SalesInvoiceEditPage() {
  const { id } = useParams<{ id: string }>();
  const invoiceId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const {
    data: invoice,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["sales-invoices", "detail", invoiceId],
    queryFn: () => getInvoice(invoiceId),
    enabled: Number.isFinite(invoiceId),
  });

  if (!Number.isFinite(invoiceId)) {
    return <Navigate to="/sales/invoices" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading invoice..." />;
  }

  if (isError || !invoice) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  // Finalized/cancelled invoices are not freely editable — bounce to the
  // read-only detail view instead (it offers Duplicate/Cancel as needed).
  if (invoice.status !== "DRAFT") {
    return <Navigate to={`/sales/invoices/${invoice.id}`} replace />;
  }

  const handleSubmit = async (values: InvoiceFormValues, action: InvoiceSubmitAction) => {
    const updated = await updateInvoice(invoiceId, toInvoicePayload(values));
    void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });

    if (action === "finalize") {
      try {
        await finalizeInvoice(updated.id);
        toast.success("Invoice updated and finalized successfully.");
      } catch (finalizeError) {
        toast.error(`Saved as draft, but finalizing failed: ${toApiError(finalizeError).message}`);
      }
    } else {
      toast.success("Invoice updated successfully.");
    }

    navigate(`/sales/invoices/${updated.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Edit Sales Invoice"
        description={`Update draft invoice ${invoice.invoice_number}.`}
      />
      <InvoiceForm
        defaultValues={invoiceToFormValues(invoice)}
        onSubmit={handleSubmit}
        allowFinalize
      />
    </div>
  );
}
