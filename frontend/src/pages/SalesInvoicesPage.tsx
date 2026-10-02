import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Ban,
  Copy,
  Download,
  Eye,
  HandCoins,
  MoreHorizontal,
  Pencil,
  Plus,
  Printer,
} from "lucide-react";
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
  DEFAULT_INVOICE_FILTERS,
  InvoiceFilters,
  type InvoiceFiltersValue,
} from "@/features/sales/InvoiceFilters";
import {
  INVOICE_ROW_TINT_BY_STATUS,
  InvoiceStatusBadge,
} from "@/features/sales/InvoiceStatusBadge";
import { ReceivePaymentDialog } from "@/features/sales/ReceivePaymentDialog";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn, formatDate } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import {
  cancelInvoice,
  downloadInvoicePdf,
  duplicateInvoice,
  listInvoices,
} from "@/services/salesInvoiceService";
import type { SalesInvoiceListItem } from "@/types/sales";

const PAGE_SIZE = 25;

/** A finalized invoice with something still owed (OVERDUE is UNPAID/PARTIALLY_PAID past due). */
function canReceivePayment(invoice: SalesInvoiceListItem): boolean {
  return (
    ["UNPAID", "PARTIALLY_PAID", "OVERDUE"].includes(invoice.status) &&
    Number(invoice.balance_amount) > 0
  );
}

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

export default function SalesInvoicesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<InvoiceFiltersValue>(DEFAULT_INVOICE_FILTERS);
  const [page, setPage] = useState(1);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [pendingCancel, setPendingCancel] = useState<SalesInvoiceListItem | null>(null);
  const [pendingReceive, setPendingReceive] = useState<SalesInvoiceListItem | null>(null);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const handleFiltersChange = (next: InvoiceFiltersValue) => {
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
    queryKey: ["sales-invoices", "list", queryParams],
    queryFn: () => listInvoices(queryParams),
    placeholderData: keepPreviousData,
  });

  const duplicateMutation = useMutation({
    mutationFn: (id: number) => duplicateInvoice(id),
    onSuccess: (newInvoice) => {
      toast.success(`Duplicated as draft ${newInvoice.invoice_number}.`);
      void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
      navigate(`/sales/invoices/${newInvoice.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (id: number) => cancelInvoice(id),
    onSuccess: () => {
      toast.success("Invoice cancelled.");
      void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
      setPendingCancel(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingCancel(null);
    },
  });

  const handleDownloadPdf = async (invoice: SalesInvoiceListItem) => {
    setDownloadingId(invoice.id);
    try {
      await downloadInvoicePdf(invoice.id, invoice.invoice_number);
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
        title="Sales Invoices"
        description="Create and manage customer invoices."
        action={
          <Button asChild>
            <Link to="/sales/invoices/new">
              <Plus className="size-4" />
              New Invoice
            </Link>
          </Button>
        }
      />

      <InvoiceFilters value={filters} onChange={handleFiltersChange} />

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
            title="No invoices match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No invoices yet."
            description="Create your first sales invoice to get started."
            action={
              <Button asChild>
                <Link to="/sales/invoices/new">
                  <Plus className="size-4" />
                  New Invoice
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
                  <TableHead>Invoice No</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Party</TableHead>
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
                {data?.results.map((invoice) => (
                  <TableRow
                    key={invoice.id}
                    className={cn("cursor-pointer", INVOICE_ROW_TINT_BY_STATUS[invoice.status])}
                    onClick={() => navigate(`/sales/invoices/${invoice.id}`)}
                  >
                    <TableCell className="font-medium">{invoice.invoice_number}</TableCell>
                    <TableCell>{formatDate(invoice.invoice_date)}</TableCell>
                    <TableCell className="max-w-48 truncate" title={invoice.party_name}>
                      {invoice.party_name}
                    </TableCell>
                    <TableCell>{formatDate(invoice.due_date)}</TableCell>
                    <TableCell>{formatCurrency(invoice.grand_total)}</TableCell>
                    <TableCell>{formatCurrency(invoice.paid_amount)}</TableCell>
                    <TableCell>{formatCurrency(invoice.balance_amount)}</TableCell>
                    <TableCell>
                      <InvoiceStatusBadge status={invoice.status} />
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
                            aria-label={`Actions for ${invoice.invoice_number}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem
                            onSelect={() => navigate(`/sales/invoices/${invoice.id}`)}
                          >
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          {invoice.status === "DRAFT" && (
                            <DropdownMenuItem
                              onSelect={() => navigate(`/sales/invoices/${invoice.id}/edit`)}
                            >
                              <Pencil className="size-4" />
                              Edit
                            </DropdownMenuItem>
                          )}
                          {canReceivePayment(invoice) && (
                            <DropdownMenuItem onSelect={() => setPendingReceive(invoice)}>
                              <HandCoins className="size-4" />
                              Receive Payment
                            </DropdownMenuItem>
                          )}
                          <DropdownMenuItem
                            onSelect={() =>
                              window.open(`/sales/invoices/${invoice.id}/print`, "_blank")
                            }
                          >
                            <Printer className="size-4" />
                            Print
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            disabled={downloadingId === invoice.id}
                            onSelect={() => void handleDownloadPdf(invoice)}
                          >
                            <Download className="size-4" />
                            Download PDF
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => duplicateMutation.mutate(invoice.id)}>
                            <Copy className="size-4" />
                            Duplicate
                          </DropdownMenuItem>
                          {invoice.status !== "DRAFT" && invoice.status !== "CANCELLED" && (
                            <DropdownMenuItem onSelect={() => setPendingCancel(invoice)}>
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

      <ReceivePaymentDialog
        invoice={pendingReceive}
        onOpenChange={(open) => !open && setPendingReceive(null)}
      />

      <ConfirmDialog
        open={pendingCancel !== null}
        onOpenChange={(open) => !open && setPendingCancel(null)}
        title="Cancel invoice"
        description={`This marks ${pendingCancel?.invoice_number} as cancelled. It will be kept for record-keeping but will no longer count as outstanding. This cannot be undone.`}
        confirmLabel="Cancel Invoice"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => pendingCancel && cancelMutation.mutate(pendingCancel.id)}
      />
    </div>
  );
}
