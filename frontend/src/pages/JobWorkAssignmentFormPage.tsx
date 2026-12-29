import { useQuery } from "@tanstack/react-query";
import { Link, Navigate, useNavigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/useAuth";
import { JobWorkAssignmentForm } from "@/features/job-work/JobWorkAssignmentForm";
import {
  canEditAssignment,
  canManageJobWorkProduction,
  hasAssignableQuantity,
} from "@/features/job-work/assignment-rules";
import { entriesRoute, isEntryId, useJobWorkEntry } from "@/features/job-work/useJobWorkEntry";
import { toApiError } from "@/services/apiClient";
import { assignmentKeys, getAssignment } from "@/services/jobWorkAssignmentService";

export default function JobWorkAssignmentFormPage() {
  const { id, assignmentId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const entryId = Number(id);
  const recordId = Number(assignmentId);
  const editing = assignmentId !== undefined;
  const entry = useJobWorkEntry(entryId);
  const assignment = useQuery({
    queryKey: assignmentKeys.detail(recordId),
    queryFn: () => getAssignment(recordId),
    enabled: isEntryId(entryId) && isEntryId(recordId),
  });

  if (!isEntryId(entryId) || (editing && !isEntryId(recordId)))
    return <Navigate to={entriesRoute} replace />;
  if (entry.isPending || (editing && assignment.isPending))
    return <LoadingState label="Loading assignment…" />;
  const failed = entry.isError ? entry : editing && assignment.isError ? assignment : null;
  if (failed)
    return (
      <ErrorState
        message={toApiError(failed.error).message}
        onRetry={() => void failed.refetch()}
      />
    );
  if (!entry.data) return null;
  const record = assignment.data;
  const available = editing
    ? record && record.job_work_entry === entryId && canEditAssignment(entry.data, record)
    : canManageJobWorkProduction(user?.role) && hasAssignableQuantity(entry.data);
  if (!available) {
    return (
      <div className="space-y-4">
        <ErrorState
          title="Assignment unavailable"
          message="This assignment action is unavailable for your role or the current entry status."
        />
        <Button asChild variant="outline">
          <Link to={`${entriesRoute}/${entryId}#assignments`}>View assignments</Link>
        </Button>
      </div>
    );
  }
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title={editing ? "Edit Assignment" : "Assign Machine & Karigar"} />
      <JobWorkAssignmentForm
        key={record?.id ?? entryId}
        entry={entry.data}
        assignment={record}
        onClose={() => navigate(`${entriesRoute}/${entryId}#assignments`)}
      />
    </div>
  );
}
