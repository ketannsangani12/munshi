import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Eye, MoreHorizontal, Pencil, Plus, Trash2 } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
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
import {
  DEFAULT_STOCK_ADJUSTMENT_FILTERS,
  StockAdjustmentFilters,
  type StockAdjustmentFiltersValue,
} from "@/features/inventory/StockAdjustmentFilters";
import {
  STOCK_ADJUSTMENT_ROW_TINT_BY_STATUS,
  StockAdjustmentStatusBadge,
} from "@/features/inventory/StockAdjustmentStatusBadge";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import {
  cancelStockAdjustment,
  deleteStockAdjustment,
  listStockAdjustments,
} from "@/services/stockAdjustmentService";
import type { StockAdjustmentListItem } from "@/types/inventory";

const PAGE_SIZE = 25;

function formatDateOnly(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(iso));
}

type PendingAction = { type: "cancel" | "delete"; adjustment: StockAdjustmentListItem } | null;

export default function StockAdjustmentsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<StockAdjustmentFiltersValue>(
    DEFAULT_STOCK_ADJUSTMENT_FILTERS,
  );
  const [page, setPage] = useState(1);
  const [pendingAction, setPendingAction] = useState<PendingAction>(null);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const handleFiltersChange = (next: StockAdjustmentFiltersValue) => {
    setFilters(next);
    setPage(1);
  };

  const queryParams = {
    search: debouncedSearch || undefined,
    status: filters.status === "ALL" ? undefined : filters.status,
    reason: filters.reason === "ALL" ? undefined : filters.reason,
    date_from: filters.dateFrom || undefined,
    date_to: filters.dateTo || undefined,
    page,
    page_size: PAGE_SIZE,
  };

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["stock-adjustments", "list", queryParams],
    queryFn: () => listStockAdjustments(queryParams),
    placeholderData: keepPreviousData,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["stock-adjustments"] });
    void queryClient.invalidateQueries({ queryKey: ["inventory"] });
  };

  const cancelMutation = useMutation({
    mutationFn: (id: number) => cancelStockAdjustment(id),
    onSuccess: () => {
      toast.success("Stock adjustment cancelled.");
      invalidate();
      setPendingAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => deleteStockAdjustment(id),
    onSuccess: () => {
      toast.success("Draft stock adjustment deleted.");
      invalidate();
      setPendingAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingAction(null);
    },
  });

  const hasFilters =
    filters.search !== "" ||
    filters.status !== "ALL" ||
    filters.reason !== "ALL" ||
    filters.dateFrom !== "" ||
    filters.dateTo !== "";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Stock Adjustments"
        description="Manually correct stock for physical counts, damage, loss, or found stock."
        action={
          <Button asChild>
            <Link to="/stock-adjustments/new">
              <Plus className="size-4" />
              New Stock Adjustment
            </Link>
          </Button>
        }
      />

      <StockAdjustmentFilters value={filters} onChange={handleFiltersChange} />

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
            title="No stock adjustments match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No stock adjustments yet."
            description="Create one to correct stock after a physical count, damage, or loss."
            action={
              <Button asChild>
                <Link to="/stock-adjustments/new">
                  <Plus className="size-4" />
                  New Stock Adjustment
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
                  <TableHead>Adjustment No.</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Reason</TableHead>
                  <TableHead>Items</TableHead>
                  <TableHead>Created By</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="bg-background sticky right-0 border-l text-right">
                    Actions
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.results.map((adjustment) => (
                  <TableRow
                    key={adjustment.id}
                    className={cn(
                      "cursor-pointer",
                      STOCK_ADJUSTMENT_ROW_TINT_BY_STATUS[adjustment.status],
                    )}
                    onClick={() => navigate(`/stock-adjustments/${adjustment.id}`)}
                  >
                    <TableCell className="font-medium">{adjustment.adjustment_number}</TableCell>
                    <TableCell>{formatDateOnly(adjustment.adjustment_date)}</TableCell>
                    <TableCell>{adjustment.reason_display}</TableCell>
                    <TableCell>{adjustment.item_count}</TableCell>
                    <TableCell>{adjustment.created_by_name || "—"}</TableCell>
                    <TableCell>
                      <StockAdjustmentStatusBadge status={adjustment.status} />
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
                            aria-label={`Actions for ${adjustment.adjustment_number}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem
                            onSelect={() => navigate(`/stock-adjustments/${adjustment.id}`)}
                          >
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          {adjustment.status === "DRAFT" && (
                            <>
                              <DropdownMenuItem
                                onSelect={() =>
                                  navigate(`/stock-adjustments/${adjustment.id}/edit`)
                                }
                              >
                                <Pencil className="size-4" />
                                Edit
                              </DropdownMenuItem>
                              <DropdownMenuItem
                                onSelect={() =>
                                  setPendingAction({ type: "delete", adjustment })
                                }
                              >
                                <Trash2 className="size-4" />
                                Delete
                              </DropdownMenuItem>
                            </>
                          )}
                          {adjustment.status === "RECORDED" && (
                            <DropdownMenuItem
                              onSelect={() => setPendingAction({ type: "cancel", adjustment })}
                            >
                              <Ban className="size-4" />
                              Cancel
                            </DropdownMenuItem>
                          )}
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
        open={pendingAction?.type === "cancel"}
        onOpenChange={(open) => !open && setPendingAction(null)}
        title="Cancel stock adjustment"
        description={`This marks ${pendingAction?.adjustment.adjustment_number} as cancelled and reverses its stock movements. This cannot be undone.`}
        confirmLabel="Cancel Adjustment"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => pendingAction && cancelMutation.mutate(pendingAction.adjustment.id)}
      />

      <ConfirmDialog
        open={pendingAction?.type === "delete"}
        onOpenChange={(open) => !open && setPendingAction(null)}
        title="Delete draft"
        description={`Are you sure you want to permanently delete draft stock adjustment ${pendingAction?.adjustment.adjustment_number}? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => pendingAction && deleteMutation.mutate(pendingAction.adjustment.id)}
      />
    </div>
  );
}
