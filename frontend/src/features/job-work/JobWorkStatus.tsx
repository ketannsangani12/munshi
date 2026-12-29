import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { Badge } from "@/components/ui/badge";

export function JobWorkStatusBadge({ isActive }: { isActive: boolean }) {
  return (
    <Badge variant={isActive ? "success" : "secondary"}>{isActive ? "Active" : "Inactive"}</Badge>
  );
}

interface JobWorkStatusDialogProps {
  recordName: string;
  entity: "machine" | "karigar";
  nextActive: boolean | null;
  isSaving: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function JobWorkStatusDialog({
  recordName,
  entity,
  nextActive,
  isSaving,
  onCancel,
  onConfirm,
}: JobWorkStatusDialogProps) {
  const action = nextActive ? "Activate" : "Deactivate";
  const unavailableFor = entity === "machine" ? "selection lists" : "new job work assignments";

  return (
    <ConfirmDialog
      open={nextActive !== null}
      onOpenChange={(open) => !open && !isSaving && onCancel()}
      title={`${action} ${entity}`}
      description={
        nextActive
          ? `${recordName} will be available for selection.`
          : `${recordName} will be hidden from ${unavailableFor}.`
      }
      confirmLabel={action}
      variant={nextActive ? "default" : "destructive"}
      isLoading={isSaving}
      onConfirm={onConfirm}
    />
  );
}
