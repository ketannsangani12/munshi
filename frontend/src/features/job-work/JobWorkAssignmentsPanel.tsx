import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Eye, Loader2, Pencil, Plus, XCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/features/auth/useAuth";
import { formatReportValue } from "@/features/reports/report-format";
import { formatDate, formatDateTime } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import {
  assignmentKeys,
  assignmentPageSize,
  cancelAssignment,
  listAssignmentHistory,
  listAssignments,
  markAssignmentReady,
} from "@/services/jobWorkAssignmentService";
import type { JobWorkAssignment } from "@/types/jobWorkAssignment";
import type { JobWorkEntry } from "@/types/jobWorkEntry";

import {
  AssignmentProductionDialog,
  ProductionDuration,
  type AssignmentDialogAction,
} from "./AssignmentProductionDialog";
import { JobWorkAssignmentDialog } from "./JobWorkAssignmentDialog";
import { ProductionProgress } from "./ProductionProgress";
import { jobWorkTimeZone } from "./entry-schema";
import { invalidateAssignmentQueries } from "./assignment-queries";
import {
  canEditAssignment,
  canManageJobWorkProduction,
  hasAssignableQuantity,
} from "./assignment-rules";
import { entriesRoute } from "./useJobWorkEntry";

function AssignmentHistory({ entryId }: { entryId: number }) {
  const [page, setPage] = useState(1);
  const history = useQuery({
    queryKey: assignmentKeys.history(entryId, page),
    queryFn: () => listAssignmentHistory(entryId, page),
    placeholderData: keepPreviousData,
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle>History</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {history.isPending ? (
          <LoadingState label="Loading history…" />
        ) : history.isError ? (
          <ErrorState
            message={toApiError(history.error).message}
            onRetry={() => void history.refetch()}
          />
        ) : history.data.count === 0 ? (
          <p className="text-muted-foreground text-sm">No job work history yet.</p>
        ) : (
          <>
            <ol className="ml-2 space-y-4 border-l pl-4">
              {history.data.results.map((event) => (
                <li
                  key={event.id}
                  className="before:bg-primary relative min-w-0 break-words before:absolute before:top-1.5 before:-left-5 before:size-2 before:rounded-full"
                >
                  <p className="text-sm">{event.description}</p>
                  <p className="text-muted-foreground text-xs">
                    {event.performed_by_name || "Former user"} ·{" "}
                    <time dateTime={event.created_at}>
                      {formatDateTime(event.created_at, jobWorkTimeZone)}
                    </time>
                  </p>
                </li>
              ))}
            </ol>
            <Pagination
              page={page}
              pageSize={assignmentPageSize}
              count={history.data.count}
              onPageChange={(next) => {
                if (!history.isPlaceholderData) setPage(next);
              }}
            />
          </>
        )}
      </CardContent>
    </Card>
  );
}

const assignmentStatus = {
  ASSIGNED: { label: "Assigned", variant: "secondary" },
  IN_PROGRESS: { label: "In Progress", variant: "warning" },
  COMPLETED: { label: "Completed", variant: "success" },
  CANCELLED: { label: "Cancelled", variant: "secondary" },
} as const;

export function JobWorkAssignmentsPanel({ entry }: { entry: JobWorkEntry }) {
  const client = useQueryClient();
  const { user } = useAuth();
  const canManageProduction = canManageJobWorkProduction(user?.role);
  const [production, setProduction] = useState<{
    item: JobWorkAssignment;
    action: AssignmentDialogAction;
    sampledAt: number;
  } | null>(null);
  const [page, setPage] = useState(1);
  const [assigning, setAssigning] = useState(false);
  const [cancelling, setCancelling] = useState<JobWorkAssignment | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const assignments = useQuery({
    queryKey: assignmentKeys.list(entry.id, page),
    queryFn: () => listAssignments(entry.id, page),
    placeholderData: keepPreviousData,
  });
  const cancellation = useMutation({
    mutationFn: ({ id, note }: { id: number; note: string }) => cancelAssignment(id, note),
    onSuccess: (saved) => {
      invalidateAssignmentQueries(client, saved);
      toast.success("Assignment cancelled. Quantity is available for reassignment.");
      setCancelling(null);
    },
    onError: (failure) => {
      const details = toApiError(failure);
      setError(
        details.details?.non_field_errors?.join(" ") ||
          details.details?.cancellation_reason?.join(" ") ||
          details.message,
      );
    },
  });
  const readyMutation = useMutation({
    mutationFn: markAssignmentReady,
    onSuccess: (saved) => {
      invalidateAssignmentQueries(client, saved);
      toast.success("Assignment marked ready to deliver.");
    },
    onError: (failure) => toast.error(toApiError(failure).message),
  });
  const path = `${entriesRoute}/${entry.id}`;
  const productionQuantities = [
    { label: "Available to assign", value: entry.unassigned_quantity },
    { label: "In production", value: entry.in_production_quantity },
    { label: "Pending production", value: entry.pending_production_quantity },
  ].filter(({ value }) => Number(value) > 0);
  function openProduction(item: JobWorkAssignment, action: AssignmentDialogAction) {
    setProduction({ item, action, sampledAt: assignments.dataUpdatedAt });
  }

  function confirmCancel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!cancelling || cancellation.isPending) return;
    setError("");
    cancellation.mutate({ id: cancelling.id, note: reason });
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Production Summary</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <ProductionProgress entry={entry} />
          {productionQuantities.length > 0 && (
            <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,8rem),1fr))] gap-2 text-sm">
              {productionQuantities.map(({ label, value }) => (
                <div key={label} className="bg-muted/60 min-w-0 rounded-md p-3">
                  <dt className="text-muted-foreground text-xs">{label}</dt>
                  <dd className="mt-1 font-semibold break-words tabular-nums">
                    {formatReportValue("quantity", value)} {entry.unit_name}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </CardContent>
      </Card>
      <section
        id="assignments"
        className="scroll-mt-6 space-y-3"
        aria-labelledby="assignment_heading"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="assignment_heading" className="text-lg font-semibold">
            Machine &amp; Karigar Assignments
          </h2>
          {canManageProduction && hasAssignableQuantity(entry) && (
            <Button onClick={() => setAssigning(true)} aria-haspopup="dialog">
              <Plus />
              Assign Machine &amp; Karigar
            </Button>
          )}
        </div>
        {assignments.isPending ? (
          <LoadingState label="Loading assignments…" />
        ) : assignments.isError ? (
          <ErrorState
            message={toApiError(assignments.error).message}
            onRetry={() => void assignments.refetch()}
          />
        ) : assignments.data.count === 0 ? (
          <EmptyState
            title="No assignments yet."
            description="Allocate received kapad to a machine and karigar."
          />
        ) : (
          <>
            <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {assignments.data.results.map((item) => {
                const status = assignmentStatus[item.status];
                const productionTimestamp = item.completed_at ?? item.started_at;
                return (
                  <li key={item.id} className="min-w-0">
                    <Card className="flex h-full flex-col">
                      <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 p-4">
                        <div className="min-w-0">
                          <CardTitle className="leading-tight break-words">
                            {item.machine_number}
                          </CardTitle>
                          <p className="text-muted-foreground mt-1 text-sm break-words">
                            {item.karigar_name}
                          </p>
                        </div>
                        <Badge variant={status.variant}>{status.label}</Badge>
                      </CardHeader>
                      <CardContent className="flex-1 px-4 pb-4 text-sm">
                        <p className="font-semibold tabular-nums">
                          {formatReportValue("quantity", item.assigned_quantity)} {item.unit_name}
                        </p>
                        <p className="text-muted-foreground mt-1">
                          {productionTimestamp ? (
                            <>
                              {item.completed_at ? "Completed " : "Started "}
                              <time dateTime={productionTimestamp}>
                                {formatDateTime(productionTimestamp, jobWorkTimeZone)}
                              </time>
                              {" · "}
                              <ProductionDuration
                                assignment={item}
                                sampledAt={assignments.dataUpdatedAt}
                              />
                            </>
                          ) : (
                            <>
                              Assigned{" "}
                              <time dateTime={item.assignment_date}>
                                {formatDate(item.assignment_date)}
                              </time>
                            </>
                          )}
                        </p>
                      </CardContent>
                      <CardFooter className="flex-wrap gap-2 border-t p-3">
                        {canManageProduction && item.status === "IN_PROGRESS" && (
                          <Button size="sm" onClick={() => openProduction(item, "complete")}>
                            <Check /> Mark as Completed
                          </Button>
                        )}
                        {canManageProduction && item.status === "COMPLETED" && !item.ready_at && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={readyMutation.isPending}
                            onClick={() => readyMutation.mutate(item.id)}
                          >
                            <Check /> Mark as Ready to Deliver
                          </Button>
                        )}
                        {item.ready_at && <Badge variant="success">Ready to Deliver</Badge>}
                        {canEditAssignment(entry, item) && (
                          <>
                            <Button asChild size="sm" variant="outline">
                              <Link to={`${path}/assignments/${item.id}/edit`}>
                                <Pencil /> Edit assignment
                              </Link>
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => {
                                setReason("");
                                setError("");
                                setCancelling(item);
                              }}
                            >
                              <XCircle /> Cancel assignment
                            </Button>
                          </>
                        )}
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => openProduction(item, "view")}
                        >
                          <Eye /> Details
                        </Button>
                      </CardFooter>
                    </Card>
                  </li>
                );
              })}
            </ul>
            <Pagination
              page={page}
              pageSize={assignmentPageSize}
              count={assignments.data.count}
              onPageChange={(next) => {
                if (!assignments.isPlaceholderData) setPage(next);
              }}
            />
          </>
        )}
      </section>
      <AssignmentHistory entryId={entry.id} />
      {assigning && <JobWorkAssignmentDialog entry={entry} onClose={() => setAssigning(false)} />}
      {production && (
        <AssignmentProductionDialog
          entry={entry}
          assignment={production.item}
          action={production.action}
          sampledAt={production.sampledAt}
          onClose={() => setProduction(null)}
        />
      )}

      <Dialog
        open={Boolean(cancelling)}
        onOpenChange={(open) => {
          if (!open && !cancellation.isPending) setCancelling(null);
        }}
      >
        <DialogContent className="w-[calc(100%-2rem)]" showCloseButton={!cancellation.isPending}>
          <DialogHeader>
            <DialogTitle>Cancel Assignment</DialogTitle>
            <DialogDescription>
              The assigned quantity will become available for reassignment.
            </DialogDescription>
          </DialogHeader>
          <form className="space-y-4" onSubmit={confirmCancel}>
            <div className="space-y-2">
              <Label htmlFor="cancellation_reason">Cancellation Reason (optional)</Label>
              <Textarea
                id="cancellation_reason"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
              />
              {error && (
                <p role="alert" className="text-destructive text-sm">
                  {error}
                </p>
              )}
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setCancelling(null)}
                disabled={cancellation.isPending}
              >
                Keep Assignment
              </Button>
              <Button type="submit" variant="destructive" disabled={cancellation.isPending}>
                {cancellation.isPending && <Loader2 className="size-4 animate-spin" />}Cancel
                Assignment
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
