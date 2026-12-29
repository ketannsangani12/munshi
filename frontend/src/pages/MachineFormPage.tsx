import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { MachineForm } from "@/features/job-work/MachineForm";
import { toApiError } from "@/services/apiClient";
import { getMachine, machineKeys } from "@/services/machineService";

export default function MachineFormPage() {
  const { id } = useParams();
  const isEditing = id !== undefined;
  const machineId = Number(id);
  const validId = Number.isSafeInteger(machineId) && machineId > 0;
  const machine = useQuery({
    queryKey: machineKeys.detail(machineId),
    queryFn: () => getMachine(machineId),
    enabled: isEditing && validId,
  });

  if (isEditing && !validId) return <Navigate to="/job-work/machines" replace />;
  if (isEditing && machine.isPending) return <LoadingState label="Loading machine…" />;
  if (isEditing && machine.isError) {
    return (
      <ErrorState
        message={toApiError(machine.error).message}
        onRetry={() => void machine.refetch()}
      />
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title={isEditing ? "Edit Machine" : "Add Machine"} />
      <MachineForm key={machine.data?.id ?? "new"} machine={machine.data} />
    </div>
  );
}
