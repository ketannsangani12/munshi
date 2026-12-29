import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { JobWorkMasterDetail } from "@/features/job-work/JobWorkMasterDetail";
import { useKarigar } from "@/features/job-work/useKarigars";
import { toApiError } from "@/services/apiClient";

export default function KarigarDetailPage() {
  const { id } = useParams();
  const karigarId = Number(id);
  const karigar = useKarigar(karigarId);

  if (!Number.isSafeInteger(karigarId) || karigarId <= 0) {
    return <Navigate to="/job-work/karigars" replace />;
  }
  if (karigar.isPending) return <LoadingState label="Loading karigar…" />;
  if (karigar.isError) {
    return (
      <ErrorState
        message={toApiError(karigar.error).message}
        onRetry={() => void karigar.refetch()}
      />
    );
  }

  return (
    <JobWorkMasterDetail
      title="Karigar"
      route="/job-work/karigars"
      primary={{ label: "Karigar Name", value: karigar.data.name }}
      secondary={{ label: "Mobile Number", value: karigar.data.mobile_number }}
      data={karigar.data}
    />
  );
}
