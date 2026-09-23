import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Copy, Download, Eye, MoreHorizontal, Pencil, Plus, Printer } from "lucide-react";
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
  DEFAULT_PURCHASE_BILL_FILTERS,
  PurchaseBillFilters,
  type PurchaseBillFiltersValue,
} from "@/features/purchases/PurchaseBillFilters";
import {
  PURCHASE_BILL_ROW_TINT_BY_STATUS,
  PurchaseBillStatusBadge,
} from "@/features/purchases/PurchaseBillStatusBadge";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import {
  cancelPurchaseBill,
  downloadPurchaseBillPdf,
  duplicatePurchaseBill,
  listPurchaseBills,
} from "@/services/purchaseBillService";
import type { PurchaseBillListItem } from "@/types/purchaseBill";

const PAGE_SIZE = 25;

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function formatDateOnly(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(iso));
}

/** Mirrors pages/SalesInvoicesPage.tsx — see that file for the precedent this follows. */
export default function PurchaseBillsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<PurchaseBillFiltersValue>(DEFAULT_PURCHASE_BILL_FILTERS);
  const [page, setPage] = useState(1);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [pendingCancel, setPendingCancel] = useState<PurchaseBillListItem | null>(null);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const handleFiltersChange = (next: PurchaseBillFiltersValue) => {
    setFilters(next);
    setPage(1);
  };

  const queryParams = {
    search: debouncedSearch || undefined,
    status: filters.status === "ALL" ? undefined : filters.status,
    party: filters.partyId ?? undefined,
    date_from: filters.dateFrom || undefined,
    date_to: filters.dateTo || undefined,
    page,
    page_size: PAGE_SIZE,
  };

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["purchase-bills", "list", queryParams],
    queryFn: () => listPurchaseBills(queryParams),
    placeholderData: keepPreviousData,
  });

  const duplicateMutation = useMutation({
    mutationFn: (id: number) => duplicatePurchaseBill(id),
    onSuccess: (newBill) => {
      toast.success(`Duplicated as draft ${newBill.bill_number}.`);
      void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });
      navigate(`/purchases/bills/${newBill.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (id: number) => cancelPurchaseBill(id),
    onSuccess: () => {
      toast.success("Bill cancelled.");
      void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });
      setPendingCancel(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingCancel(null);
    },
  });

  const handleDownloadPdf = async (bill: PurchaseBillListItem) => {
    setDownloadingId(bill.id);
    try {
      await downloadPurchaseBillPdf(bill.id, bill.bill_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setDownloadingId(null);
    }
  };

  const hasFilters =
    filters.search !== "" ||
    filters.status !== "ALL" ||
    filters.partyId !== null ||
    filters.dateFrom !== "" ||
    filters.dateTo !== "";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Purchase Bills"
        description="Bills you receive from your suppliers."
        action={
          <Button asChild>
            <Link to="/purchases/bills/new">
              <Plus className="size-4" />
              New Bill
            </Link>
          </Button>
        }
      />

      <PurchaseBillFilters value={filters} onChange={handleFiltersChange} />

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
            title="No bills match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No purchase bills yet."
            description="Record your first purchase bill to get started."
            action={
              <Button asChild>
                <Link to="/purchases/bills/new">
                  <Plus className="size-4" />
                  New Bill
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
                  <TableHead>Bill No.</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Supplier</TableHead>
                  <TableHead>Due Date</TableHead>
                  <TableHead>Total</TableHead>
                  <TableHead>Paid</TableHead>
                  <TableHead>Balance</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="bg-background sticky right-0 border-l text-right">
                    Actions
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.results.map((bill) => (
                  <TableRow
                    key={bill.id}
                    className={cn("cursor-pointer", PURCHASE_BILL_ROW_TINT_BY_STATUS[bill.status])}
                    onClick={() => navigate(`/purchases/bills/${bill.id}`)}
                  >
                    <TableCell className="font-medium">{bill.bill_number}</TableCell>
                    <TableCell>{formatDateOnly(bill.bill_date)}</TableCell>
                    <TableCell className="max-w-48 truncate" title={bill.party_name}>
                      {bill.party_name}
                    </TableCell>
                    <TableCell>{formatDateOnly(bill.due_date)}</TableCell>
                    <TableCell>{formatCurrency(bill.total_amount)}</TableCell>
                    <TableCell>{formatCurrency(bill.paid_amount)}</TableCell>
                    <TableCell>{formatCurrency(bill.balance_amount)}</TableCell>
                    <TableCell>
                      <PurchaseBillStatusBadge status={bill.status} />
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
                            aria-label={`Actions for ${bill.bill_number}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem
                            onSelect={() => navigate(`/purchases/bills/${bill.id}`)}
                          >
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          {bill.status === "DRAFT" && (
                            <DropdownMenuItem
                              onSelect={() => navigate(`/purchases/bills/${bill.id}/edit`)}
                            >
                              <Pencil className="size-4" />
                              Edit
                            </DropdownMenuItem>
                          )}
                          <DropdownMenuItem
                            onSelect={() =>
                              window.open(`/purchases/bills/${bill.id}/print`, "_blank")
                            }
                          >
                            <Printer className="size-4" />
                            Print
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            disabled={downloadingId === bill.id}
                            onSelect={() => void handleDownloadPdf(bill)}
                          >
                            <Download className="size-4" />
                            Download PDF
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => duplicateMutation.mutate(bill.id)}>
                            <Copy className="size-4" />
                            Duplicate
                          </DropdownMenuItem>
                          {bill.status !== "DRAFT" && bill.status !== "CANCELLED" && (
                            <DropdownMenuItem onSelect={() => setPendingCancel(bill)}>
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
        open={pendingCancel !== null}
        onOpenChange={(open) => !open && setPendingCancel(null)}
        title="Cancel bill"
        description={`This marks ${pendingCancel?.bill_number} as cancelled. It will be kept for record-keeping but will no longer count as outstanding. This cannot be undone.`}
        confirmLabel="Cancel Bill"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => pendingCancel && cancelMutation.mutate(pendingCancel.id)}
      />
    </div>
  );
}
