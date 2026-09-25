import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import {
  toCreditNotePayload,
  type CreditNoteFormValues,
} from "@/features/credit-notes/credit-note-schema";
import {
  CreditNoteForm,
  type CreditNoteSubmitAction,
} from "@/features/credit-notes/CreditNoteForm";
import { toApiError } from "@/services/apiClient";
import { getCreditNote, recordCreditNote, updateCreditNote } from "@/services/creditNoteService";
import type { CreditNote } from "@/types/creditNote";

function creditNoteToFormValues(creditNote: CreditNote): CreditNoteFormValues {
  return {
    party: creditNote.party.id,
    sales_invoice: creditNote.sales_invoice.id,
    credit_note_date: creditNote.credit_note_date,
    reason: creditNote.reason,
    description: creditNote.description,
    tax_mode: creditNote.tax_mode,
    discount_type: creditNote.discount_type,
    discount_value: Number(creditNote.discount_value),
    notes: creditNote.notes,
    terms_and_conditions: creditNote.terms_and_conditions,
    return_to_stock: creditNote.return_to_stock,
    items: creditNote.items.map((line) => ({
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

export default function CreditNoteEditPage() {
  const { id } = useParams<{ id: string }>();
  const creditNoteId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const {
    data: creditNote,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["credit-notes", "detail", creditNoteId],
    queryFn: () => getCreditNote(creditNoteId),
    enabled: Number.isFinite(creditNoteId),
  });

  if (!Number.isFinite(creditNoteId)) {
    return <Navigate to="/credit-notes" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading credit note..." />;
  }

  if (isError || !creditNote) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  // Recorded/adjusted/cancelled credit notes are not freely editable —
  // bounce to the read-only detail view instead (it offers Duplicate/Cancel).
  if (creditNote.status !== "DRAFT") {
    return <Navigate to={`/credit-notes/${creditNote.id}`} replace />;
  }

  const handleSubmit = async (values: CreditNoteFormValues, action: CreditNoteSubmitAction) => {
    const updated = await updateCreditNote(creditNoteId, toCreditNotePayload(values));
    void queryClient.invalidateQueries({ queryKey: ["credit-notes"] });

    if (action === "record") {
      try {
        await recordCreditNote(updated.id);
        toast.success("Credit note updated and recorded successfully.");
        void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
      } catch (recordError) {
        toast.error(`Saved as draft, but recording failed: ${toApiError(recordError).message}`);
      }
    } else {
      toast.success("Credit note updated successfully.");
    }

    navigate(`/credit-notes/${updated.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Edit Credit Note"
        description={`Update draft credit note ${creditNote.credit_note_number}.`}
      />
      <CreditNoteForm
        defaultValues={creditNoteToFormValues(creditNote)}
        onSubmit={handleSubmit}
        allowRecord
      />
    </div>
  );
}
