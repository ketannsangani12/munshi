import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, Navigate, useParams } from "react-router";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { StockStatusBadge } from "@/features/inventory/StockStatusBadge";
import { toApiError } from "@/services/apiClient";
import { getStockDetail, listStockMovements } from "@/services/inventoryService";
import { STOCK_MOVEMENT_TYPE_LABELS, type StockMovementType } from "@/types/inventory";

const PAGE_SIZE = 25;

function formatDateOnly(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(iso));
}

type MovementTypeFilter = "ALL" | StockMovementType;

/**
 * Stock Detail page (spec §28): summary cards for one item plus its full
 * movement history with a running balance (computed server-side via a SQL
 * window function — see apps.inventory.views.StockMovementListView).
 */
export default function StockDetailPage() {
  const { itemId } = useParams<{ itemId: string }>();
  const numericItemId = Number(itemId);

  const [page, setPage] = useState(1);
  const [movementType, setMovementType] = useState<MovementTypeFilter>("ALL");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const {
    data: detail,
    isLoading: isLoadingDetail,
    isError: isDetailError,
    error: detailError,
    refetch: refetchDetail,
  } = useQuery({
    queryKey: ["inventory", "detail", numericItemId],
    queryFn: () => getStockDetail(numericItemId),
    enabled: Number.isFinite(numericItemId),
  });

  const movementParams = {
    movement_type: movementType === "ALL" ? undefined : movementType,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    page,
    page_size: PAGE_SIZE,
  };

  const {
    data: movements,
    isLoading: isLoadingMovements,
    isFetching: isFetchingMovements,
  } = useQuery({
    queryKey: ["inventory", "movements", numericItemId, movementParams],
    queryFn: () => listStockMovements(numericItemId, movementParams),
    enabled: Number.isFinite(numericItemId),
    placeholderData: keepPreviousData,
  });

  if (!Number.isFinite(numericItemId)) {
    return <Navigate to="/inventory" replace />;
  }

  if (isLoadingDetail) {
    return <LoadingState label="Loading stock detail..." />;
  }

  if (isDetailError || !detail) {
    return (
      <ErrorState message={toApiError(detailError).message} onRetry={() => void refetchDetail()} />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">{detail.name}</h1>
          <div className="flex items-center gap-2">
            <StockStatusBadge status={detail.stock_status} />
            {detail.item_code && (
              <span className="text-muted-foreground text-sm">{detail.item_code}</span>
            )}
            <span className="text-muted-foreground text-sm">{detail.category_name}</span>
          </div>
        </div>
        <Button asChild variant="outline">
          <Link to={`/items/${detail.id}`}>View Item</Link>
        </Button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="pt-6">
            <p className="text-muted-foreground text-xs">Current Stock</p>
            <p className="text-2xl font-semibold">
              {Number(detail.current_stock)} <span className="text-sm font-normal">{detail.unit_name}</span>
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <p className="text-muted-foreground text-xs">Minimum Stock Level</p>
            <p className="text-2xl font-semibold">{Number(detail.minimum_stock_level)}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <p className="text-muted-foreground text-xs">Total Stock In</p>
            <p className="text-success text-2xl font-semibold">
              +{Number(detail.total_stock_in)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-6">
            <p className="text-muted-foreground text-xs">Total Stock Out</p>
            <p className="text-destructive text-2xl font-semibold">
              -{Number(detail.total_stock_out)}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <CardTitle>Movement History</CardTitle>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <Select
              value={movementType}
              onValueChange={(next: MovementTypeFilter) => {
                setMovementType(next);
                setPage(1);
              }}
            >
              <SelectTrigger className="sm:w-48">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="ALL">All Movement Types</SelectItem>
                {Object.entries(STOCK_MOVEMENT_TYPE_LABELS).map(([type, label]) => (
                  <SelectItem key={type} value={type}>
                    {label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <div className="flex items-center gap-2">
              <DatePicker
                value={dateFrom}
                onChange={(next) => {
                  setDateFrom(next);
                  setPage(1);
                }}
                placeholder="From"
                className="sm:w-40"
                aria-label="From date"
              />
              <span className="text-muted-foreground text-sm">to</span>
              <DatePicker
                value={dateTo}
                onChange={(next) => {
                  setDateTo(next);
                  setPage(1);
                }}
                placeholder="To"
                className="sm:w-40"
                aria-label="To date"
              />
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {isLoadingMovements ? (
            <div className="space-y-2">
              {Array.from({ length: 5 }).map((_, index) => (
                <Skeleton key={index} className="h-10 w-full" />
              ))}
            </div>
          ) : (
            <div
              className={isFetchingMovements ? "opacity-60 transition-opacity" : undefined}
            >
              <div className="overflow-x-auto rounded-lg border">
                <Table className="min-w-[760px]">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Date</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead>Reference</TableHead>
                      <TableHead>Stock In</TableHead>
                      <TableHead>Stock Out</TableHead>
                      <TableHead>Balance</TableHead>
                      <TableHead>Notes</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {movements?.results.length === 0 && (
                      <TableRow>
                        <TableCell
                          colSpan={7}
                          className="text-muted-foreground py-8 text-center text-sm"
                        >
                          No stock movements yet.
                        </TableCell>
                      </TableRow>
                    )}
                    {movements?.results.map((movement) => (
                      <TableRow key={movement.id}>
                        <TableCell>{formatDateOnly(movement.movement_date)}</TableCell>
                        <TableCell>{movement.movement_type_display}</TableCell>
                        <TableCell>{movement.reference_number || "—"}</TableCell>
                        <TableCell className="text-success">
                          {Number(movement.quantity_in) > 0 ? `+${Number(movement.quantity_in)}` : "—"}
                        </TableCell>
                        <TableCell className="text-destructive">
                          {Number(movement.quantity_out) > 0 ? `-${Number(movement.quantity_out)}` : "—"}
                        </TableCell>
                        <TableCell className="font-medium">{Number(movement.balance)}</TableCell>
                        <TableCell className="max-w-48 truncate" title={movement.notes}>
                          {movement.notes || "—"}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              {movements && (
                <div className="mt-4">
                  <Pagination
                    page={page}
                    pageSize={PAGE_SIZE}
                    count={movements.count}
                    onPageChange={setPage}
                  />
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
