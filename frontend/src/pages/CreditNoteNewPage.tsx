import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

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
import { createCreditNote, recordCreditNote } from "@/services/creditNoteService";

export default function CreditNoteNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const handleSubmit = async (values: CreditNoteFormValues, action: CreditNoteSubmitAction) => {
    // Creation errors (validation, etc.) propagate to CreditNoteForm's own
    // error banner — nothing has been persisted yet, so the form stays put.
    const creditNote = await createCreditNote(toCreditNotePayload(values));
    void queryClient.invalidateQueries({ queryKey: ["credit-notes"] });

    if (action === "record") {
      try {
        await recordCreditNote(creditNote.id);
        toast.success("Credit note created and recorded successfully.");
        void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
      } catch (error) {
        // The draft itself was saved successfully — only recording failed —
        // so route to the new credit note instead of stranding the user here.
        toast.error(`Saved as draft, but recording failed: ${toApiError(error).message}`);
      }
    } else {
      toast.success("Credit note saved as draft.");
    }

    navigate(`/credit-notes/${creditNote.id}`);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="New Credit Note"
        description="Issue a credit note against a sales invoice."
      />
      <CreditNoteForm onSubmit={handleSubmit} allowRecord />
    </div>
  );
}
