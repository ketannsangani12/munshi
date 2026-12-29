import { useState } from "react";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useUnitsForSelect } from "@/features/items/useUnitsForSelect";
import { toApiError } from "@/services/apiClient";
import type { Machine } from "@/types/machine";

import { JobWorkEntryForm } from "./JobWorkEntryForm";
import { defaultJobWorkUnit } from "./entry-schema";

export function MachineJobWorkEntryDialog({
  machine,
  onClose,
}: {
  machine: Machine;
  onClose: () => void;
}) {
  const [submitting, setSubmitting] = useState(false);
  const units = useUnitsForSelect();

  return (
    <Dialog open onOpenChange={(open) => !open && !submitting && onClose()}>
      <DialogContent
        className="max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] overflow-y-auto sm:max-w-2xl"
        showCloseButton={!submitting}
      >
        <DialogHeader>
          <DialogTitle>Add Job Work on {machine.machine_number}</DialogTitle>
          <DialogDescription>
            The full received quantity will be assigned to this machine, and production will start
            when you save.
          </DialogDescription>
        </DialogHeader>
        {units.isPending ? (
          <LoadingState label="Loading units…" />
        ) : units.isError ? (
          <ErrorState
            message={toApiError(units.error).message}
            onRetry={() => void units.refetch()}
          />
        ) : (
          <JobWorkEntryForm
            machine={machine}
            defaultUnit={defaultJobWorkUnit(units.data.results)}
            onClose={onClose}
            onSubmittingChange={setSubmitting}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
