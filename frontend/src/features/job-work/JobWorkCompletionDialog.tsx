import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useState } from "react";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { formatReportValue } from "@/features/reports/report-format";
import { toApiError } from "@/services/apiClient";
import {
  assignmentKeys,
  assignmentPageSize,
  listAssignments,
} from "@/services/jobWorkAssignmentService";
import type { JobWorkAssignment } from "@/types/jobWorkAssignment";
import type { JobWorkEntry } from "@/types/jobWorkEntry";

import { AssignmentProductionDialog } from "./AssignmentProductionDialog";

export function JobWorkCompletionDialog({
  entry,
  onClose,
}: {
  entry: JobWorkEntry;
  onClose: () => void;
}) {
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<JobWorkAssignment | null>(null);
  const running = useQuery({
    queryKey: assignmentKeys.list(entry.id, page, "IN_PROGRESS"),
    queryFn: () => listAssignments(entry.id, page, "IN_PROGRESS"),
  });
  const assignment = selected ?? (running.data?.count === 1 ? running.data.results[0] : null);

  if (assignment) {
    return (
      <AssignmentProductionDialog
        entry={entry}
        assignment={assignment}
        action="complete"
        sampledAt={running.dataUpdatedAt}
        onClose={onClose}
        confirmLabel="Complete Job Work"
      />
    );
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Complete Job Work</DialogTitle>
          <DialogDescription>
            Select the machine whose work is complete for challan {entry.challan_number}.
          </DialogDescription>
        </DialogHeader>
        {running.isPending ? (
          <LoadingState label="Loading running assignments…" />
        ) : running.isError ? (
          <ErrorState
            message={toApiError(running.error).message}
            onRetry={() => void running.refetch()}
          />
        ) : running.data.count === 0 ? (
          <p className="text-muted-foreground text-sm">This entry has no running assignments.</p>
        ) : (
          <>
            <ul className="space-y-2">
              {running.data.results.map((item) => (
                <li key={item.id}>
                  <Button
                    type="button"
                    variant="outline"
                    className="h-auto w-full justify-between gap-3 px-3 py-2 text-left whitespace-normal"
                    onClick={() => setSelected(item)}
                  >
                    <span className="min-w-0 break-words">
                      <span className="block font-medium">{item.machine_number}</span>
                      <span className="text-muted-foreground block text-xs">
                        {item.karigar_name} ·{" "}
                        {formatReportValue("quantity", item.assigned_quantity)} {item.unit_name}
                      </span>
                    </span>
                    <ChevronRight />
                  </Button>
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              pageSize={assignmentPageSize}
              count={running.data.count}
              onPageChange={setPage}
            />
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
