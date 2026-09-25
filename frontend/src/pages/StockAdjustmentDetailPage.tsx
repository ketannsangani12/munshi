import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, CheckCircle2, Pencil, Trash2 } from "lucide-react";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { StockAdjustmentStatusBadge } from "@/features/inventory/StockAdjustmentStatusBadge";
import { toApiError } from "@/services/apiClient";
import {
  cancelStockAdjustment,
  deleteStockAdjustment,
  getStockAdjustment,
  recordStockAdjustment,
} from "@/services/stockAdjustmentService";

function formatDateOnly(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(iso));
}

function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(iso),
  );
}

interface InfoFieldProps {
  label: string;
  value?: string;
}

function InfoField({ label, value }: InfoFieldProps) {
  return (
    <div>
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className="text-foreground text-sm">{value || "—"}</p>
    </div>
  );
}

type ConfirmAction = "record" | "cancel" | "delete" | null;

/** Mirrors pages/DebitNoteDetailPage.tsx structurally, minus the money/PDF machinery. */
export default function StockAdjustmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const adjustmentId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);

  const {
    data: adjustment,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["stock-adjustments", "detail", adjustmentId],
    queryFn: () => getStockAdjustment(adjustmentId),
    enabled: Number.isFinite(adjustmentId),
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["stock-adjustments"] });
    void queryClient.invalidateQueries({ queryKey: ["inventory"] });
  };

  const recordMutation = useMutation({
    mutationFn: () => recordStockAdjustment(adjustmentId),
    onSuccess: () => {
      toast.success("Stock adjustment recorded successfully.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelStockAdjustment(adjustmentId),
    onSuccess: () => {
      toast.success("Stock adjustment cancelled.");
      invalidate();
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteStockAdjustment(adjustmentId),
    onSuccess: () => {
      toast.success("Draft stock adjustment deleted.");
      invalidate();
      navigate("/stock-adjustments");
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  if (!Number.isFinite(adjustmentId)) {
    return <Navigate to="/stock-adjustments" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading stock adjustment..." />;
  }

  if (isError || !adjustment) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const isDraft = adjustment.status === "DRAFT";
  const isRecorded = adjustment.status === "RECORDED";

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">
            {adjustment.adjustment_number}
          </h1>
          <div className="flex items-center gap-2">
            <StockAdjustmentStatusBadge status={adjustment.status} />
            <span className="text-muted-foreground text-sm">{adjustment.reason_display}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {isDraft && (
            <>
              <Button
                variant="outline"
                onClick={() => navigate(`/stock-adjustments/${adjustment.id}/edit`)}
              >
                <Pencil className="size-4" />
                Edit
              </Button>
              <Button onClick={() => setConfirmAction("record")}>
                <CheckCircle2 className="size-4" />
                Record
              </Button>
              <Button variant="destructive" onClick={() => setConfirmAction("delete")}>
                <Trash2 className="size-4" />
                Delete
              </Button>
            </>
          )}
          {isRecorded && (
            <Button variant="destructive" onClick={() => setConfirmAction("cancel")}>
              <Ban className="size-4" />
              Cancel Adjustment
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Adjustment Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField label="Adjustment Date" value={formatDateOnly(adjustment.adjustment_date)} />
          <InfoField label="Reason" value={adjustment.reason_display} />
          <InfoField label="Created By" value={adjustment.created_by_name} />
        </CardContent>
      </Card>

      {adjustment.notes && (
        <Card>
          <CardHeader>
            <CardTitle>Notes</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-foreground text-sm whitespace-pre-wrap">{adjustment.notes}</p>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Items</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto rounded-lg border">
            <Table className="min-w-[640px]">
              <TableHeader>
                <TableRow>
                  <TableHead>Item</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Quantity</TableHead>
                  <TableHead>Notes</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {adjustment.items.map((line) => (
                  <TableRow key={line.id}>
                    <TableCell>
                      <div className="font-medium">{line.item_name}</div>
                      {line.item_code && (
                        <div className="text-muted-foreground text-xs">{line.item_code}</div>
                      )}
                    </TableCell>
                    <TableCell>
                      {line.adjustment_type === "ADJUSTMENT_IN" ? "Adjustment In" : "Adjustment Out"}
                    </TableCell>
                    <TableCell>
                      {Number(line.quantity)} {line.unit_name}
                    </TableCell>
                    <TableCell className="max-w-48 truncate" title={line.notes}>
                      {line.notes || "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Metadata</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <InfoField label="Created By" value={adjustment.created_by_name} />
            <InfoField label="Created" value={formatDateTime(adjustment.created_at)} />
            <InfoField label="Last Updated" value={formatDateTime(adjustment.updated_at)} />
          </div>
          <Separator className="my-4" />
          <p className="text-muted-foreground text-xs">
            {isDraft
              ? "This stock adjustment is a draft — it can still be freely edited or deleted."
              : isRecorded
                ? "This stock adjustment is recorded — its number and line items are locked. Use Cancel to void it."
                : "This stock adjustment is cancelled — its stock movements have been reversed."}
          </p>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmAction === "record"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Record stock adjustment"
        description="Once recorded, this adjustment immediately updates stock for its line items. It can no longer be freely edited. Continue?"
        confirmLabel="Record"
        isLoading={recordMutation.isPending}
        onConfirm={() => recordMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "cancel"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Cancel stock adjustment"
        description="This marks the adjustment as cancelled and reverses its stock movements. This cannot be undone."
        confirmLabel="Cancel Adjustment"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "delete"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Delete draft"
        description={`Are you sure you want to permanently delete draft stock adjustment ${adjustment.adjustment_number}? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}
