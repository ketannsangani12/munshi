import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { formatReportValue } from "@/features/reports/report-format";
import { formatDate, formatDateTime } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { completeProduction } from "@/services/jobWorkAssignmentService";
import type { JobWorkAssignment } from "@/types/jobWorkAssignment";
import type { JobWorkEntry } from "@/types/jobWorkEntry";

import { invalidateAssignmentQueries } from "./assignment-queries";
import { jobWorkTimeZone, jobWorkToday } from "./entry-schema";

export type AssignmentDialogAction = "complete" | "view";

function ElapsedDuration({ seconds, sampledAt }: { seconds: number; sampledAt: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <>
      {formatProductionDuration(
        seconds + Math.max(0, Math.floor((now - (sampledAt || now)) / 1000)),
      )}
    </>
  );
}

function formatProductionDuration(seconds: number | null) {
  if (seconds === null) return "—";
  const minutes = Math.floor(seconds / 60);
  if (minutes === 0) return "Less than a minute";
  const units = [
    [Math.floor(minutes / 1440), "day"],
    [Math.floor(minutes / 60) % 24, "hour"],
    [minutes % 60, "minute"],
  ] as const;
  return units
    .filter(([quantity]) => quantity > 0)
    .slice(0, 2)
    .map(([quantity, unit]) => `${quantity} ${unit}${quantity === 1 ? "" : "s"}`)
    .join(" ");
}

export function ProductionDuration({
  assignment,
  sampledAt,
}: {
  assignment: JobWorkAssignment;
  sampledAt: number;
}) {
  const seconds = assignment.production_duration_seconds;
  if (assignment.status === "IN_PROGRESS" && seconds !== null) {
    return <ElapsedDuration seconds={seconds} sampledAt={sampledAt} />;
  }
  return <>{formatProductionDuration(seconds)}</>;
}

export function AssignmentProductionDialog({
  entry,
  assignment,
  action,
  sampledAt,
  onClose,
  confirmLabel = "Mark as Completed",
}: {
  entry: JobWorkEntry;
  assignment: JobWorkAssignment;
  action: AssignmentDialogAction;
  sampledAt: number;
  onClose: () => void;
  confirmLabel?: string;
}) {
  const client = useQueryClient();
  const submitting = useRef(false);
  const [completionDate, setCompletionDate] = useState("");
  const today = jobWorkToday();
  const startedDate = assignment.started_at?.slice(0, 10);
  const mutation = useMutation({
    mutationFn: (date: string) => completeProduction(assignment.id, date),
    onSuccess: (saved) => {
      invalidateAssignmentQueries(client, saved);
      toast.success("Production completed.");
      onClose();
    },
    onSettled: () => {
      submitting.current = false;
    },
  });
  const error = mutation.isError ? toApiError(mutation.error) : null;
  const dateError = error?.details?.completion_date?.join(" ");
  const title = {
    complete: "Confirm Job Completion",
    view: "Assignment Details",
  }[action];
  const description = {
    complete:
      "Are you sure the embroidery work for the entire assigned quantity has been completed?",
    view: "Production and allocation information for this assignment.",
  }[action];
  const facts = [
    ["Party Name", entry.party_name],
    ["Challan Number", entry.challan_number],
    ["Design Number", entry.design_number],
    ["Machine Number", assignment.machine_number],
    ["Karigar Name", assignment.karigar_name],
    [
      "Assigned Quantity",
      `${formatReportValue("quantity", assignment.assigned_quantity)} ${assignment.unit_name}`,
    ],
  ];
  function confirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (action === "view" || !completionDate || submitting.current) return;
    submitting.current = true;
    mutation.mutate(completionDate);
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !mutation.isPending && onClose()}>
      <DialogContent
        className="max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] overflow-y-auto"
        showCloseButton={!mutation.isPending}
      >
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <form className="space-y-4" onSubmit={confirm}>
          <dl className="[&_dt]:text-muted-foreground grid gap-3 text-sm sm:grid-cols-2 [&_dd]:break-words">
            {facts.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
            <div>
              <dt>Production Start</dt>
              <dd>
                {assignment.started_at
                  ? formatDateTime(assignment.started_at, jobWorkTimeZone)
                  : "—"}
              </dd>
            </div>
            <div>
              <dt>Duration</dt>
              <dd>
                <ProductionDuration assignment={assignment} sampledAt={sampledAt} />
              </dd>
            </div>
            {action === "view" && (
              <>
                <div>
                  <dt>Assignment Date</dt>
                  <dd>{formatDate(assignment.assignment_date)}</dd>
                </div>
                <div>
                  <dt>Production Completion</dt>
                  <dd>
                    {assignment.completed_at
                      ? formatDateTime(assignment.completed_at, jobWorkTimeZone)
                      : "—"}
                  </dd>
                </div>
                <div>
                  <dt>Notes</dt>
                  <dd>{assignment.notes || "—"}</dd>
                </div>
                {assignment.cancellation_reason && (
                  <div>
                    <dt>Cancellation Reason</dt>
                    <dd>{assignment.cancellation_reason}</dd>
                  </div>
                )}
              </>
            )}
          </dl>
          {action === "complete" && (
            <div className="space-y-2">
              <Label htmlFor="completion_date">Completion date (required)</Label>
              <DatePicker
                id="completion_date"
                value={completionDate}
                min={startedDate}
                max={today}
                placeholder="Select the completion date"
                disabled={mutation.isPending}
                aria-invalid={Boolean(dateError)}
                aria-describedby={dateError ? "completion_date_error" : "completion_date_hint"}
                onChange={(value) => {
                  setCompletionDate(value);
                  mutation.reset();
                }}
              />
              {dateError && (
                <p id="completion_date_error" role="alert" className="text-destructive text-sm">
                  {dateError}
                </p>
              )}
              <p id="completion_date_hint" className="text-muted-foreground text-sm">
                {completionDate && completionDate < today
                  ? "For an earlier date, duration is calculated through the end of that day."
                  : "Confirming completes this assignment and frees its machine for the next job."}
              </p>
            </div>
          )}
          {error && !dateError && (
            <p role="alert" className="text-destructive text-sm">
              {error.details?.machine?.join(" ") ||
                error.details?.karigar?.join(" ") ||
                error.details?.assigned_quantity?.join(" ") ||
                error.details?.started_at?.join(" ") ||
                error.details?.non_field_errors?.join(" ") ||
                error.message}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={mutation.isPending}>
              {action === "view" ? "Close" : "Cancel"}
            </Button>
            {action !== "view" && (
              <Button type="submit" disabled={mutation.isPending || !completionDate}>
                {mutation.isPending && <Loader2 className="size-4 animate-spin" />}
                {confirmLabel}
              </Button>
            )}
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
