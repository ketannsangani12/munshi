import { Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { KarigarForm } from "@/features/job-work/KarigarForm";
import { useKarigar } from "@/features/job-work/useKarigars";
import { toApiError } from "@/services/apiClient";

export default function KarigarFormPage() {
  const { id } = useParams();
  const isEditing = id !== undefined;
  const karigarId = Number(id);
  const karigar = useKarigar(karigarId);

  if (isEditing && (!Number.isSafeInteger(karigarId) || karigarId <= 0)) {
    return <Navigate to="/job-work/karigars" replace />;
  }
  if (isEditing && karigar.isPending) return <LoadingState label="Loading karigar…" />;
  if (isEditing && karigar.isError) {
    return (
      <ErrorState
        message={toApiError(karigar.error).message}
        onRetry={() => void karigar.refetch()}
      />
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title={isEditing ? "Edit Karigar" : "Add Karigar"} />
      <KarigarForm key={karigar.data?.id ?? "new"} karigar={karigar.data} />
    </div>
  );
}
