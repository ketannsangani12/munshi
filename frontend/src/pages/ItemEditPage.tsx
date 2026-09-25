import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { ItemForm } from "@/features/items/ItemForm";
import type { ItemFormValues } from "@/features/items/item-schema";
import { toApiError } from "@/services/apiClient";
import { getItem, updateItem } from "@/services/itemService";
import type { Item } from "@/types/item";

function itemToFormValues(item: Item): ItemFormValues {
  return {
    name: item.name,
    item_code: item.item_code,
    item_type: item.item_type,
    category: item.category,
    unit: item.unit,
    hsn_sac: item.hsn_sac,
    gst_rate: Number(item.gst_rate),
    sale_price: Number(item.sale_price),
    purchase_price: Number(item.purchase_price),
    track_inventory: item.track_inventory,
    opening_stock: Number(item.opening_stock),
    opening_stock_rate: Number(item.opening_stock_rate),
    opening_stock_date: item.opening_stock_date,
    minimum_stock_level: Number(item.minimum_stock_level),
    description: item.description,
    is_active: item.is_active,
  };
}

export default function ItemEditPage() {
  const { id } = useParams<{ id: string }>();
  const itemId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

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

  const updateMutation = useMutation({
    mutationFn: (values: ItemFormValues) => updateItem(itemId, values),
    onSuccess: (updated) => {
      toast.success("Item updated successfully.");
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      navigate(`/items/${updated.id}`);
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

  const handleSubmit = async (values: ItemFormValues) => {
    await updateMutation.mutateAsync(values);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title="Edit Item" description={`Update details for ${item.name}.`} />
      <ItemForm
        defaultValues={itemToFormValues(item)}
        onSubmit={handleSubmit}
        submitLabel="Save Item"
      />
    </div>
  );
}
