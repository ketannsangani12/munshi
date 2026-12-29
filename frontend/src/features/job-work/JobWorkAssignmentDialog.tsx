import { useState } from "react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { JobWorkEntry } from "@/types/jobWorkEntry";

import { JobWorkAssignmentForm } from "./JobWorkAssignmentForm";
import { useJobWorkEntry } from "./useJobWorkEntry";

export function JobWorkAssignmentDialog({
  entry,
  onClose,
}: {
  entry: JobWorkEntry;
  onClose: () => void;
}) {
  const [submitting, setSubmitting] = useState(false);
  const latest = useJobWorkEntry(entry.id);

  return (
    <Dialog open onOpenChange={(open) => !open && !submitting && onClose()}>
      <DialogContent
        className="max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] overflow-y-auto sm:max-w-2xl"
        showCloseButton={!submitting}
      >
        <DialogHeader>
          <DialogTitle>Assign Machine &amp; Karigar</DialogTitle>
          <DialogDescription>Production starts when you save this assignment.</DialogDescription>
        </DialogHeader>
        <JobWorkAssignmentForm
          entry={latest.data ?? entry}
          onClose={onClose}
          onSubmittingChange={setSubmitting}
        />
      </DialogContent>
    </Dialog>
  );
}
