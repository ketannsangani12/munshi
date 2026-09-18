import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/PageHeader";
import { toInvoicePayload, type InvoiceFormValues } from "@/features/sales/invoice-schema";
import { InvoiceForm, type InvoiceSubmitAction } from "@/features/sales/InvoiceForm";
import { toApiError } from "@/services/apiClient";
import { createInvoice, finalizeInvoice } from "@/services/salesInvoiceService";

export default function SalesInvoiceNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const handleSubmit = async (values: InvoiceFormValues, action: InvoiceSubmitAction) => {
    // Creation errors (validation, etc.) propagate to InvoiceForm's own
    // error banner — nothing has been persisted yet, so the form stays put.
    const invoice = await createInvoice(toInvoicePayload(values));
    void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });

    if (action === "finalize") {
      try {
        await finalizeInvoice(invoice.id);
        toast.success("Invoice created and finalized successfully.");
      } catch (error) {
        // The draft itself was saved successfully — only finalize failed —
        // so route to the new invoice instead of stranding the user here.
        toast.error(`Saved as draft, but finalizing failed: ${toApiError(error).message}`);
      }
    } else {
      toast.success("Invoice saved as draft.");
    }

    navigate(`/sales/invoices/${invoice.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader title="New Sales Invoice" description="Create a new sales invoice." />
      <InvoiceForm onSubmit={handleSubmit} allowFinalize />
    </div>
  );
}
