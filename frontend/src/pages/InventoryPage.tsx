import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Plus, Warehouse } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  DEFAULT_INVENTORY_FILTERS,
  InventoryFilters,
  type InventoryFiltersValue,
} from "@/features/inventory/InventoryFilters";
import { STOCK_ROW_TINT_BY_STATUS, StockStatusBadge } from "@/features/inventory/StockStatusBadge";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { listInventory } from "@/services/inventoryService";

const PAGE_SIZE = 25;

function formatDateOnly(iso: string | null): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(iso));
}

/**
 * Basic Inventory overview — a quantity-only stock ledger view, not a
 * warehouse management system. Lists every ``track_inventory`` Item with
 * its cached current stock; the Stock Adjustments list lives at its own
 * top-level route (see lib/navigation.ts) since it's a full document type,
 * not a sub-view of this page.
 */
export default function InventoryPage() {
  const navigate = useNavigate();
  const [filters, setFilters] = useState<InventoryFiltersValue>(DEFAULT_INVENTORY_FILTERS);
  const [page, setPage] = useState(1);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const handleFiltersChange = (next: InventoryFiltersValue) => {
    setFilters(next);
    setPage(1);
  };

  const queryParams = {
    search: debouncedSearch || undefined,
    category: filters.categoryId ?? undefined,
    stock_status: filters.stockStatus === "ALL" ? undefined : filters.stockStatus,
    page,
    page_size: PAGE_SIZE,
  };

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["inventory", "list", queryParams],
    queryFn: () => listInventory(queryParams),
    placeholderData: keepPreviousData,
  });

  const hasFilters =
    filters.search !== "" || filters.categoryId !== null || filters.stockStatus !== "ALL";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Inventory"
        description="Simple, transaction-based stock levels for your items."
        action={
          <Button asChild variant="outline">
            <Link to="/stock-adjustments/new">
              <Plus className="size-4" />
              New Stock Adjustment
            </Link>
          </Button>
        }
      />

      <InventoryFilters value={filters} onChange={handleFiltersChange} />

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
            icon={Warehouse}
            title="No inventory-tracked items yet."
            description='Enable "Track Inventory" on a product or material item to see it here.'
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
                  <TableHead>Category</TableHead>
                  <TableHead>Current Stock</TableHead>
                  <TableHead>Minimum Stock</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Last Movement</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.results.map((row) => (
                  <TableRow
                    key={row.id}
                    className={cn("cursor-pointer", STOCK_ROW_TINT_BY_STATUS[row.stock_status])}
                    onClick={() => navigate(`/inventory/${row.id}`)}
                  >
                    <TableCell className="font-medium">
                      {row.name}
                      {row.item_code && (
                        <span className="text-muted-foreground ml-1.5 text-xs">
                          {row.item_code}
                        </span>
                      )}
                    </TableCell>
                    <TableCell>{row.category_name}</TableCell>
                    <TableCell>
                      {Number(row.current_stock)} {row.unit_name}
                    </TableCell>
                    <TableCell>{Number(row.minimum_stock_level)}</TableCell>
                    <TableCell>
                      <StockStatusBadge status={row.stock_status} />
                    </TableCell>
                    <TableCell>{formatDateOnly(row.last_movement_date)}</TableCell>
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
    </div>
  );
}
