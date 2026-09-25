import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Power, PowerOff, Trash2, Warehouse } from "lucide-react";
import { Link, Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { ItemStatusBadge } from "@/features/items/ItemStatusBadge";
import { ItemTypeBadge } from "@/features/items/ItemTypeBadge";
import { toApiError } from "@/services/apiClient";
import { deleteItem, getItem, updateItem } from "@/services/itemService";

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function formatDate(iso: string): string {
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

export default function ItemDetailPage() {
  const { id } = useParams<{ id: string }>();
  const itemId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<"toggle" | "delete" | null>(null);

  const {
    data: item,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["items", "detail", itemId],
    queryFn: () => getItem(itemId),
    enabled: Number.isFinite(itemId),
  });

  const toggleActiveMutation = useMutation({
    mutationFn: () => updateItem(itemId, { is_active: !item?.is_active }),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active ? "Item activated successfully." : "Item deactivated successfully.",
      );
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteItem(itemId),
    onSuccess: () => {
      toast.success("Item deleted successfully.");
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      navigate("/items");
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  if (!Number.isFinite(itemId)) {
    return <Navigate to="/items" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading item..." />;
  }

  if (isError || !item) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">{item.name}</h1>
          <div className="flex items-center gap-2">
            <ItemTypeBadge itemType={item.item_type} />
            <ItemStatusBadge isActive={item.is_active} />
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Button variant="outline" onClick={() => navigate(`/items/${item.id}/edit`)}>
            <Pencil className="size-4" />
            Edit
          </Button>
          <Button variant="outline" onClick={() => setConfirmAction("toggle")}>
            {item.is_active ? (
              <>
                <PowerOff className="size-4" />
                Deactivate
              </>
            ) : (
              <>
                <Power className="size-4" />
                Activate
              </>
            )}
          </Button>
          <Button variant="destructive" onClick={() => setConfirmAction("delete")}>
            <Trash2 className="size-4" />
            Delete
          </Button>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Basic Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField label="Item Name" value={item.name} />
          <InfoField label="Item Code" value={item.item_code} />
          <InfoField label="Category" value={item.category_name} />
          <InfoField label="Unit" value={`${item.unit_name}`} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Pricing</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <InfoField label="Sale Price" value={formatCurrency(item.sale_price)} />
          <InfoField label="Purchase Price" value={formatCurrency(item.purchase_price)} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Tax</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <InfoField label="HSN/SAC" value={item.hsn_sac} />
          <InfoField label="GST Rate" value={`${Number(item.gst_rate)}%`} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Opening Stock</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <InfoField
            label="Opening Stock"
            value={
              item.item_type === "SERVICE"
                ? "Not applicable"
                : `${Number(item.opening_stock)} ${item.unit_name}`
            }
          />
          <InfoField label="Opening Stock Rate" value={formatCurrency(item.opening_stock_rate)} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Inventory</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <InfoField label="Track Inventory" value={item.track_inventory ? "Yes" : "No"} />
          {item.track_inventory && (
            <>
              <InfoField
                label="Current Stock"
                value={`${Number(item.current_stock)} ${item.unit_name}`}
              />
              <InfoField label="Minimum Stock Level" value={Number(item.minimum_stock_level).toString()} />
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Additional Information</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-foreground text-sm whitespace-pre-wrap">{item.description || "—"}</p>
          <Separator className="my-4" />
          <div className="grid gap-4 sm:grid-cols-2">
            <InfoField label="Created" value={formatDate(item.created_at)} />
            <InfoField label="Last Updated" value={formatDate(item.updated_at)} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Stock &amp; Sales History</CardTitle>
        </CardHeader>
        <CardContent>
          {item.track_inventory ? (
            <Button asChild variant="outline">
              <Link to={`/inventory/${item.id}`}>
                <Warehouse className="size-4" />
                View Stock Movement History
              </Link>
            </Button>
          ) : (
            <EmptyState
              title="This item doesn't track inventory."
              description='Enable "Track Inventory" on the item form to see its stock movement history here.'
            />
          )}
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmAction === "toggle"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title={item.is_active ? "Deactivate item" : "Activate item"}
        description={
          item.is_active
            ? `Are you sure you want to deactivate ${item.name}? It will no longer appear in item selection lists.`
            : `Are you sure you want to activate ${item.name}?`
        }
        confirmLabel={item.is_active ? "Deactivate" : "Activate"}
        variant={item.is_active ? "destructive" : "default"}
        isLoading={toggleActiveMutation.isPending}
        onConfirm={() => toggleActiveMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "delete"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Delete item"
        description={`Are you sure you want to permanently delete ${item.name}? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}
