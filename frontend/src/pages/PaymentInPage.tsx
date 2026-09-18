import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Download, Eye, MoreHorizontal, Pencil, Plus, Printer } from "lucide-react";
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
import { PaymentModeBadge } from "@/features/payments/PaymentModeBadge";
import {
  DEFAULT_PAYMENT_FILTERS,
  PaymentFilters,
  type PaymentFiltersValue,
} from "@/features/payments/PaymentFilters";
import { PaymentStatusBadge } from "@/features/payments/PaymentStatusBadge";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { toApiError } from "@/services/apiClient";
import { cancelPaymentIn, downloadPaymentReceiptPdf, listPaymentsIn } from "@/services/paymentInService";
import type { PaymentInListItem } from "@/types/payment";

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

export default function PaymentInPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<PaymentFiltersValue>(DEFAULT_PAYMENT_FILTERS);
  const [page, setPage] = useState(1);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [pendingCancel, setPendingCancel] = useState<PaymentInListItem | null>(null);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const handleFiltersChange = (next: PaymentFiltersValue) => {
    setFilters(next);
    setPage(1);
  };

  const queryParams = {
    search: debouncedSearch || undefined,
    status: filters.status === "ALL" ? undefined : filters.status,
    payment_mode: filters.paymentMode === "ALL" ? undefined : filters.paymentMode,
    party: filters.partyId ?? undefined,
    date_from: filters.dateFrom || undefined,
    date_to: filters.dateTo || undefined,
    page,
    page_size: PAGE_SIZE,
  };

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["payments-in", "list", queryParams],
    queryFn: () => listPaymentsIn(queryParams),
    placeholderData: keepPreviousData,
  });

  const cancelMutation = useMutation({
    mutationFn: (id: number) => cancelPaymentIn(id),
    onSuccess: () => {
      toast.success("Payment cancelled.");
      void queryClient.invalidateQueries({ queryKey: ["payments-in"] });
      void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
      setPendingCancel(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingCancel(null);
    },
  });

  const handleDownloadPdf = async (payment: PaymentInListItem) => {
    setDownloadingId(payment.id);
    try {
      await downloadPaymentReceiptPdf(payment.id, payment.payment_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setDownloadingId(null);
    }
  };

  const hasFilters =
    filters.search !== "" ||
    filters.status !== "ALL" ||
    filters.paymentMode !== "ALL" ||
    filters.partyId !== null ||
    filters.dateFrom !== "" ||
    filters.dateTo !== "";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Payment In"
        description="Record and manage payments received from customers."
        action={
          <Button asChild>
            <Link to="/payments/in/new">
              <Plus className="size-4" />
              Record Payment
            </Link>
          </Button>
        }
      />

      <PaymentFilters value={filters} onChange={handleFiltersChange} />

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
            title="No payments match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No payments found."
            description="Record your first customer payment to get started."
            action={
              <Button asChild>
                <Link to="/payments/in/new">
                  <Plus className="size-4" />
                  Record Payment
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
                  <TableHead>Payment No</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Party</TableHead>
                  <TableHead>Amount</TableHead>
                  <TableHead>Allocated</TableHead>
                  <TableHead>Unallocated</TableHead>
                  <TableHead>Payment Mode</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="bg-background sticky right-0 border-l text-right">
                    Actions
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.results.map((payment) => (
                  <TableRow
                    key={payment.id}
                    className="cursor-pointer"
                    onClick={() => navigate(`/payments/in/${payment.id}`)}
                  >
                    <TableCell className="font-medium">{payment.payment_number}</TableCell>
                    <TableCell>{formatDateOnly(payment.payment_date)}</TableCell>
                    <TableCell className="max-w-48 truncate" title={payment.party_name}>
                      {payment.party_name}
                    </TableCell>
                    <TableCell>{formatCurrency(payment.amount)}</TableCell>
                    <TableCell>{formatCurrency(payment.allocated_amount)}</TableCell>
                    <TableCell>{formatCurrency(payment.unallocated_amount)}</TableCell>
                    <TableCell>
                      <PaymentModeBadge mode={payment.payment_mode} />
                    </TableCell>
                    <TableCell>
                      <PaymentStatusBadge status={payment.status} />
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
                            aria-label={`Actions for ${payment.payment_number}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem
                            onSelect={() => navigate(`/payments/in/${payment.id}`)}
                          >
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          {payment.status === "DRAFT" && (
                            <DropdownMenuItem
                              onSelect={() => navigate(`/payments/in/${payment.id}/edit`)}
                            >
                              <Pencil className="size-4" />
                              Edit
                            </DropdownMenuItem>
                          )}
                          <DropdownMenuItem
                            onSelect={() =>
                              window.open(`/payments/in/${payment.id}/print`, "_blank")
                            }
                          >
                            <Printer className="size-4" />
                            Print Receipt
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            disabled={downloadingId === payment.id}
                            onSelect={() => void handleDownloadPdf(payment)}
                          >
                            <Download className="size-4" />
                            Download PDF
                          </DropdownMenuItem>
                          {payment.status === "RECEIVED" && (
                            <DropdownMenuItem onSelect={() => setPendingCancel(payment)}>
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
        title="Cancel payment"
        description={`This marks ${pendingCancel?.payment_number} as cancelled and reverses its effect on any allocated invoices. This cannot be undone.`}
        confirmLabel="Cancel Payment"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => pendingCancel && cancelMutation.mutate(pendingCancel.id)}
      />
    </div>
  );
}
