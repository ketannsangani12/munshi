import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/PageHeader";
import { ItemForm } from "@/features/items/ItemForm";
import type { ItemFormValues } from "@/features/items/item-schema";
import { createItem } from "@/services/itemService";

export default function ItemNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const createMutation = useMutation({
    mutationFn: createItem,
    onSuccess: (item) => {
      toast.success("Item created successfully.");
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      navigate(`/items/${item.id}`);
    },
  });

  const handleSubmit = async (values: ItemFormValues) => {
    await createMutation.mutateAsync(values);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title="Add Item" description="Create a new product, service, or material." />
      <ItemForm onSubmit={handleSubmit} submitLabel="Save Item" />
    </div>
  );
}
