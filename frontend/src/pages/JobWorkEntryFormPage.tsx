import { Link, Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { useUnitsForSelect } from "@/features/items/useUnitsForSelect";
import { JobWorkEntryForm } from "@/features/job-work/JobWorkEntryForm";
import { canEditEntryNotes } from "@/features/job-work/assignment-rules";
import { defaultJobWorkUnit } from "@/features/job-work/entry-schema";
import { entriesRoute, isEntryId, useJobWorkEntry } from "@/features/job-work/useJobWorkEntry";
import { toApiError } from "@/services/apiClient";

export default function JobWorkEntryFormPage() {
  const { id } = useParams();
  const editing = id !== undefined;
  const entryId = Number(id);
  const entry = useJobWorkEntry(entryId);
  const units = useUnitsForSelect();

  if (editing && !isEntryId(entryId)) return <Navigate to={entriesRoute} replace />;
  if (editing && entry.isPending) return <LoadingState label="Loading job work entry…" />;
  if (!editing && units.isPending) return <LoadingState label="Loading units…" />;
  const request = editing ? entry : units;
  if (request.isError) {
    return (
      <ErrorState
        message={toApiError(request.error).message}
        onRetry={() => void request.refetch()}
      />
    );
  }
  const notesOnly = entry.data ? canEditEntryNotes(entry.data) : false;
  if (entry.data && entry.data.status !== "RECEIVED" && !notesOnly) {
    return (
      <div className="space-y-4">
        <ErrorState
          title="Entry is read-only"
          message="Only received job work entries can be edited."
        />
        <Button asChild variant="outline">
          <Link to={`${entriesRoute}/${entryId}`}>View entry</Link>
        </Button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader
        title={
          notesOnly ? "Edit Entry Notes" : editing ? "Edit Job Work Entry" : "Add Job Work Entry"
        }
      />
      <JobWorkEntryForm
        key={entry.data?.id ?? "new"}
        entry={entry.data}
        defaultUnit={defaultJobWorkUnit(units.data?.results)}
        notesOnly={notesOnly}
      />
    </div>
  );
}
