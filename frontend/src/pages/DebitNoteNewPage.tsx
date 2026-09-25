import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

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
import { createDebitNote, recordDebitNote } from "@/services/debitNoteService";

export default function DebitNoteNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const handleSubmit = async (values: DebitNoteFormValues, action: DebitNoteSubmitAction) => {
    // Creation errors (validation, etc.) propagate to DebitNoteForm's own
    // error banner — nothing has been persisted yet, so the form stays put.
    const debitNote = await createDebitNote(toDebitNotePayload(values));
    void queryClient.invalidateQueries({ queryKey: ["debit-notes"] });

    if (action === "record") {
      try {
        await recordDebitNote(debitNote.id);
        toast.success("Debit note created and recorded successfully.");
        void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });
      } catch (error) {
        // The draft itself was saved successfully — only recording failed —
        // so route to the new debit note instead of stranding the user here.
        toast.error(`Saved as draft, but recording failed: ${toApiError(error).message}`);
      }
    } else {
      toast.success("Debit note saved as draft.");
    }

    navigate(`/debit-notes/${debitNote.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="New Debit Note"
        description="Issue a debit note against a purchase bill."
      />
      <DebitNoteForm onSubmit={handleSubmit} allowRecord />
    </div>
  );
}
