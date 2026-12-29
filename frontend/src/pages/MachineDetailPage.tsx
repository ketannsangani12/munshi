import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { JobWorkMasterDetail } from "@/features/job-work/JobWorkMasterDetail";
import { toApiError } from "@/services/apiClient";
import { getMachine, machineKeys } from "@/services/machineService";

export default function MachineDetailPage() {
  const { id } = useParams();
  const machineId = Number(id);
  const validId = Number.isSafeInteger(machineId) && machineId > 0;
  const machine = useQuery({
    queryKey: machineKeys.detail(machineId),
    queryFn: () => getMachine(machineId),
    enabled: validId,
  });

  if (!validId) return <Navigate to="/job-work/machines" replace />;
  if (machine.isPending) return <LoadingState label="Loading machine…" />;
  if (machine.isError) {
    return (
      <ErrorState
        message={toApiError(machine.error).message}
        onRetry={() => void machine.refetch()}
      />
    );
  }

  return (
    <JobWorkMasterDetail
      title="Machine"
      route="/job-work/machines"
      primary={{ label: "Machine Number", value: machine.data.machine_number }}
      secondary={{ label: "Machine Name", value: machine.data.machine_name }}
      data={machine.data}
    />
  );
}
