import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import {
  toDebitNotePayload,
  type DebitNoteFormValues,
} from "@/features/debit-notes/debit-note-schema";
import {
  DebitNoteForm,
  type DebitNoteSubmitAction,
} from "@/features/debit-notes/DebitNoteForm";
import { toApiError } from "@/services/apiClient";
import { getDebitNote, recordDebitNote, updateDebitNote } from "@/services/debitNoteService";
import type { DebitNote } from "@/types/debitNote";

function debitNoteToFormValues(debitNote: DebitNote): DebitNoteFormValues {
  return {
    party: debitNote.party.id,
    purchase_bill: debitNote.purchase_bill.id,
    debit_note_date: debitNote.debit_note_date,
    reason: debitNote.reason,
    description: debitNote.description,
    tax_mode: debitNote.tax_mode,
    discount_type: debitNote.discount_type,
    discount_value: Number(debitNote.discount_value),
    notes: debitNote.notes,
    terms_and_conditions: debitNote.terms_and_conditions,
    return_to_supplier: debitNote.return_to_supplier,
    items: debitNote.items.map((line) => ({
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

export default function DebitNoteEditPage() {
  const { id } = useParams<{ id: string }>();
  const debitNoteId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const {
    data: debitNote,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["debit-notes", "detail", debitNoteId],
    queryFn: () => getDebitNote(debitNoteId),
    enabled: Number.isFinite(debitNoteId),
  });

  if (!Number.isFinite(debitNoteId)) {
    return <Navigate to="/debit-notes" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading debit note..." />;
  }

  if (isError || !debitNote) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  // Recorded/adjusted/cancelled debit notes are not freely editable —
  // bounce to the read-only detail view instead (it offers Duplicate/Cancel).
  if (debitNote.status !== "DRAFT") {
    return <Navigate to={`/debit-notes/${debitNote.id}`} replace />;
  }

  const handleSubmit = async (values: DebitNoteFormValues, action: DebitNoteSubmitAction) => {
    const updated = await updateDebitNote(debitNoteId, toDebitNotePayload(values));
    void queryClient.invalidateQueries({ queryKey: ["debit-notes"] });

    if (action === "record") {
      try {
        await recordDebitNote(updated.id);
        toast.success("Debit note updated and recorded successfully.");
        void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });
      } catch (recordError) {
        toast.error(`Saved as draft, but recording failed: ${toApiError(recordError).message}`);
      }
    } else {
      toast.success("Debit note updated successfully.");
    }

    navigate(`/debit-notes/${updated.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Edit Debit Note"
        description={`Update draft debit note ${debitNote.debit_note_number}.`}
      />
      <DebitNoteForm
        defaultValues={debitNoteToFormValues(debitNote)}
        onSubmit={handleSubmit}
        allowRecord
      />
    </div>
  );
}
