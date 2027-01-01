import { ArrowLeft, CalendarDays, Pencil } from "lucide-react";
import { useEffect } from "react";
import { Link, Navigate, useLocation, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { JobWorkEntryStatusBadge } from "@/features/job-work/JobWorkEntryStatus";
import { JobWorkAssignmentsPanel } from "@/features/job-work/JobWorkAssignmentsPanel";
import { JobWorkDeliveryPanel } from "@/features/job-work/JobWorkDeliveryPanel";
import { canEditEntryNotes } from "@/features/job-work/assignment-rules";
import { entriesRoute, isEntryId, useJobWorkEntry } from "@/features/job-work/useJobWorkEntry";
import { formatDate } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";

export default function JobWorkEntryDetailPage() {
  const { id } = useParams();
  const entryId = Number(id);
  const entry = useJobWorkEntry(entryId);
  const { hash } = useLocation();
  const loaded = Boolean(entry.data);
  useEffect(() => {
    if (loaded && hash === "#assignments") document.getElementById("assignments")?.scrollIntoView();
  }, [loaded, hash, entryId]);
  if (!isEntryId(entryId)) return <Navigate to={entriesRoute} replace />;
  if (entry.isPending) return <LoadingState label="Loading job work entry…" />;
  if (entry.isError) {
    return (
      <ErrorState message={toApiError(entry.error).message} onRetry={() => void entry.refetch()} />
    );
  }

  const data = entry.data;
  const canEdit = data.status === "RECEIVED" || canEditEntryNotes(data);

  return (
    <div className="space-y-5">
      <Button asChild size="sm" variant="ghost" className="-ml-2">
        <Link to={entriesRoute}>
          <ArrowLeft />
          Back to entries
        </Link>
      </Button>
      <Card>
        <CardContent className="space-y-4 p-4 sm:p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="min-w-0 text-2xl font-semibold tracking-tight [overflow-wrap:anywhere]">
                  {data.party_name}
                </h1>
                <JobWorkEntryStatusBadge status={data.status} />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge
                  variant="outline"
                  className="border-primary/20 bg-primary/10 text-primary max-w-full whitespace-normal"
                >
                  <span className="break-all">Challan {data.challan_number}</span>
                </Badge>
                <Badge variant="secondary" className="max-w-full whitespace-normal">
                  <span className="break-all">Design {data.design_number}</span>
                </Badge>
              </div>
              <p className="text-muted-foreground flex items-center gap-1.5 text-sm">
                <CalendarDays aria-hidden="true" className="size-4 shrink-0" />
                Received <time dateTime={data.received_date}>{formatDate(data.received_date)}</time>
              </p>
            </div>
            {canEdit && (
              <Button asChild size="sm" variant="outline">
                <Link to={`${entriesRoute}/${data.id}/edit`}>
                  <Pencil />
                  {data.active_assignment_count > 0 ? "Edit notes" : "Edit entry"}
                </Link>
              </Button>
            )}
          </div>
          {data.notes.trim() && (
            <div className="border-t pt-4 text-sm">
              <h2 className="text-muted-foreground mb-1 text-xs font-medium">Notes</h2>
              <p className="break-words whitespace-pre-wrap">{data.notes}</p>
            </div>
          )}
        </CardContent>
      </Card>
      <JobWorkAssignmentsPanel key={data.id} entry={data} />
      <JobWorkDeliveryPanel entry={data} />
    </div>
  );
}
