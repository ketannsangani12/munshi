import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Layers, ListTree, MoreHorizontal, Pencil, Plus, Power, PowerOff } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { Pagination } from "@/components/common/Pagination";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { CategoryManagerDialog } from "@/features/items/CategoryManagerDialog";
import {
  DEFAULT_ITEM_FILTERS,
  ItemFilters,
  type ItemFiltersValue,
} from "@/features/items/ItemFilters";
import { ItemStatusBadge } from "@/features/items/ItemStatusBadge";
import { ItemTypeBadge } from "@/features/items/ItemTypeBadge";
import { UnitManagerDialog } from "@/features/items/UnitManagerDialog";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { toApiError } from "@/services/apiClient";
import { listItems, updateItem } from "@/services/itemService";
import type { ItemListItem } from "@/types/item";

const PAGE_SIZE = 25;

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function formatPercent(amount: string): string {
  return `${Number(amount)}%`;
}

export default function ItemsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<ItemFiltersValue>(DEFAULT_ITEM_FILTERS);
  const [page, setPage] = useState(1);
  const [pendingToggle, setPendingToggle] = useState<ItemListItem | null>(null);
  const [managingCategories, setManagingCategories] = useState(false);
  const [managingUnits, setManagingUnits] = useState(false);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  // Reset to page 1 whenever a filter changes — done here, in the real
  // event handler, rather than in a useEffect watching filter state.
  const handleFiltersChange = (next: ItemFiltersValue) => {
    setFilters(next);
    setPage(1);
  };

  const queryParams = {
    search: debouncedSearch || undefined,
    item_type: filters.itemType === "ALL" ? undefined : filters.itemType,
    category: filters.categoryId === "ALL" ? undefined : filters.categoryId,
    is_active: filters.status === "ALL" ? undefined : filters.status === "ACTIVE",
    page,
    page_size: PAGE_SIZE,
  };

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["items", "list", queryParams],
    queryFn: () => listItems(queryParams),
    placeholderData: keepPreviousData,
  });

  const toggleActiveMutation = useMutation({
    mutationFn: (item: ItemListItem) => updateItem(item.id, { is_active: !item.is_active }),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active ? "Item activated successfully." : "Item deactivated successfully.",
      );
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      setPendingToggle(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingToggle(null);
    },
  });

  const hasFilters =
    filters.search !== "" ||
    filters.itemType !== "ALL" ||
    filters.categoryId !== "ALL" ||
    filters.status !== "ALL";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Items"
        description="Manage products, services, and materials."
        action={
          <div className="flex items-center gap-2">
            <Button variant="outline" onClick={() => setManagingCategories(true)}>
              <ListTree className="size-4" />
              Categories
            </Button>
            <Button variant="outline" onClick={() => setManagingUnits(true)}>
              <Layers className="size-4" />
              Units
            </Button>
            <Button asChild>
              <Link to="/items/new">
                <Plus className="size-4" />
                Add Item
              </Link>
            </Button>
          </div>
        }
      />

      <ItemFilters value={filters} onChange={handleFiltersChange} />

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, index) => (
            <Skeleton key={index} className="h-12 w-full" />
          ))}
        </div>
      ) : isError ? (
        <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />
      ) : data && data.results.length === 0 ? (
        hasFilters ? (
          <EmptyState
            title="No items match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No items found."
            description="Add your first product, service, or material to get started."
            action={
              <Button asChild>
                <Link to="/items/new">
                  <Plus className="size-4" />
                  Add Item
                </Link>
              </Button>
            }
          />
        )
      ) : (
        <div className={isFetching ? "opacity-60 transition-opacity" : undefined}>
          <div className="overflow-hidden rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Item</TableHead>
                  <TableHead>Item Code</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Category</TableHead>
                  <TableHead>Unit</TableHead>
                  <TableHead>Sale Price</TableHead>
                  <TableHead className="whitespace-normal">Purchase Price</TableHead>
                  <TableHead>GST</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="bg-background sticky right-0 border-l text-right">
                    Actions
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.results.map((item) => (
                  <TableRow
                    key={item.id}
                    className="cursor-pointer"
                    onClick={() => navigate(`/items/${item.id}`)}
                  >
                    <TableCell className="max-w-56 truncate font-medium" title={item.name}>
                      {item.name}
                    </TableCell>
                    <TableCell>{item.item_code || "—"}</TableCell>
                    <TableCell>
                      <ItemTypeBadge itemType={item.item_type} />
                    </TableCell>
                    <TableCell>{item.category_name}</TableCell>
                    <TableCell>{item.unit_name}</TableCell>
                    <TableCell>{formatCurrency(item.sale_price)}</TableCell>
                    <TableCell>{formatCurrency(item.purchase_price)}</TableCell>
                    <TableCell>{formatPercent(item.gst_rate)}</TableCell>
                    <TableCell>
                      <ItemStatusBadge isActive={item.is_active} />
                    </TableCell>
                    <TableCell
                      className="bg-background sticky right-0 border-l text-right"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={`Actions for ${item.name}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onSelect={() => navigate(`/items/${item.id}`)}>
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => navigate(`/items/${item.id}/edit`)}>
                            <Pencil className="size-4" />
                            Edit
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => setPendingToggle(item)}>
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
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          {data && (
            <div className="mt-4">
              <Pagination
                page={page}
                pageSize={PAGE_SIZE}
                count={data.count}
                onPageChange={setPage}
              />
            </div>
          )}
        </div>
      )}

      <ConfirmDialog
        open={pendingToggle !== null}
        onOpenChange={(open) => !open && setPendingToggle(null)}
        title={pendingToggle?.is_active ? "Deactivate item" : "Activate item"}
        description={
          pendingToggle?.is_active
            ? `Are you sure you want to deactivate ${pendingToggle?.name}? It will no longer appear in item selection lists.`
            : `Are you sure you want to activate ${pendingToggle?.name}?`
        }
        confirmLabel={pendingToggle?.is_active ? "Deactivate" : "Activate"}
        variant={pendingToggle?.is_active ? "destructive" : "default"}
        isLoading={toggleActiveMutation.isPending}
        onConfirm={() => pendingToggle && toggleActiveMutation.mutate(pendingToggle)}
      />

      <CategoryManagerDialog open={managingCategories} onOpenChange={setManagingCategories} />
      <UnitManagerDialog open={managingUnits} onOpenChange={setManagingUnits} />
    </div>
  );
}
