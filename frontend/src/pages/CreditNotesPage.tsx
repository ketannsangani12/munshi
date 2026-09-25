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
  CreditNoteFilters,
  DEFAULT_CREDIT_NOTE_FILTERS,
  type CreditNoteFiltersValue,
} from "@/features/credit-notes/CreditNoteFilters";
import {
  CREDIT_NOTE_ROW_TINT_BY_STATUS,
  CreditNoteStatusBadge,
} from "@/features/credit-notes/CreditNoteStatusBadge";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import {
  cancelCreditNote,
  downloadCreditNotePdf,
  duplicateCreditNote,
  listCreditNotes,
} from "@/services/creditNoteService";
import { CREDIT_NOTE_REASON_LABELS } from "@/types/creditNote";
import type { CreditNoteListItem } from "@/types/creditNote";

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

/** Mirrors pages/PurchaseBillsPage.tsx — see that file for the precedent this follows. */
export default function CreditNotesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<CreditNoteFiltersValue>(DEFAULT_CREDIT_NOTE_FILTERS);
  const [page, setPage] = useState(1);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [pendingCancel, setPendingCancel] = useState<CreditNoteListItem | null>(null);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const handleFiltersChange = (next: CreditNoteFiltersValue) => {
    setFilters(next);
    setPage(1);
  };

  const queryParams = {
    search: debouncedSearch || undefined,
    status: filters.status === "ALL" ? undefined : filters.status,
    reason: filters.reason === "ALL" ? undefined : filters.reason,
    party: filters.partyId ?? undefined,
    date_from: filters.dateFrom || undefined,
    date_to: filters.dateTo || undefined,
    page,
    page_size: PAGE_SIZE,
  };

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["credit-notes", "list", queryParams],
    queryFn: () => listCreditNotes(queryParams),
    placeholderData: keepPreviousData,
  });

  const duplicateMutation = useMutation({
    mutationFn: (id: number) => duplicateCreditNote(id),
    onSuccess: (newCreditNote) => {
      toast.success(`Duplicated as draft ${newCreditNote.credit_note_number}.`);
      void queryClient.invalidateQueries({ queryKey: ["credit-notes"] });
      navigate(`/credit-notes/${newCreditNote.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (id: number) => cancelCreditNote(id),
    onSuccess: () => {
      toast.success("Credit note cancelled.");
      void queryClient.invalidateQueries({ queryKey: ["credit-notes"] });
      void queryClient.invalidateQueries({ queryKey: ["sales-invoices"] });
      setPendingCancel(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingCancel(null);
    },
  });

  const handleDownloadPdf = async (creditNote: CreditNoteListItem) => {
    setDownloadingId(creditNote.id);
    try {
      await downloadCreditNotePdf(creditNote.id, creditNote.credit_note_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setDownloadingId(null);
    }
  };

  const hasFilters =
    filters.search !== "" ||
    filters.status !== "ALL" ||
    filters.reason !== "ALL" ||
    filters.partyId !== null ||
    filters.dateFrom !== "" ||
    filters.dateTo !== "";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Credit Notes"
        description="Reduce a customer's outstanding receivable — sales returns, price adjustments, billing corrections."
        action={
          <Button asChild>
            <Link to="/credit-notes/new">
              <Plus className="size-4" />
              New Credit Note
            </Link>
          </Button>
        }
      />

      <CreditNoteFilters value={filters} onChange={handleFiltersChange} />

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
            title="No credit notes match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No credit notes yet."
            description="Issue your first credit note against a sales invoice to get started."
            action={
              <Button asChild>
                <Link to="/credit-notes/new">
                  <Plus className="size-4" />
                  New Credit Note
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
                  <TableHead>Credit Note No.</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Customer</TableHead>
                  <TableHead>Sales Invoice</TableHead>
                  <TableHead>Reason</TableHead>
                  <TableHead>Total</TableHead>
                  <TableHead>Adjusted</TableHead>
                  <TableHead>Remaining</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="bg-background sticky right-0 border-l text-right">
                    Actions
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.results.map((creditNote) => (
                  <TableRow
                    key={creditNote.id}
                    className={cn(
                      "cursor-pointer",
                      CREDIT_NOTE_ROW_TINT_BY_STATUS[creditNote.status],
                    )}
                    onClick={() => navigate(`/credit-notes/${creditNote.id}`)}
                  >
                    <TableCell className="font-medium">{creditNote.credit_note_number}</TableCell>
                    <TableCell>{formatDateOnly(creditNote.credit_note_date)}</TableCell>
                    <TableCell className="max-w-40 truncate" title={creditNote.party_name}>
                      {creditNote.party_name}
                    </TableCell>
                    <TableCell>{creditNote.sales_invoice_number}</TableCell>
                    <TableCell>{CREDIT_NOTE_REASON_LABELS[creditNote.reason]}</TableCell>
                    <TableCell>{formatCurrency(creditNote.total_amount)}</TableCell>
                    <TableCell>{formatCurrency(creditNote.adjusted_amount)}</TableCell>
                    <TableCell>{formatCurrency(creditNote.remaining_amount)}</TableCell>
                    <TableCell>
                      <CreditNoteStatusBadge status={creditNote.status} />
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
                            aria-label={`Actions for ${creditNote.credit_note_number}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem
                            onSelect={() => navigate(`/credit-notes/${creditNote.id}`)}
                          >
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          {creditNote.status === "DRAFT" && (
                            <DropdownMenuItem
                              onSelect={() => navigate(`/credit-notes/${creditNote.id}/edit`)}
                            >
                              <Pencil className="size-4" />
                              Edit
                            </DropdownMenuItem>
                          )}
                          <DropdownMenuItem
                            onSelect={() =>
                              window.open(`/credit-notes/${creditNote.id}/print`, "_blank")
                            }
                          >
                            <Printer className="size-4" />
                            Print
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            disabled={downloadingId === creditNote.id}
                            onSelect={() => void handleDownloadPdf(creditNote)}
                          >
                            <Download className="size-4" />
                            Download PDF
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => duplicateMutation.mutate(creditNote.id)}>
                            <Copy className="size-4" />
                            Duplicate
                          </DropdownMenuItem>
                          {creditNote.status !== "DRAFT" && creditNote.status !== "CANCELLED" && (
                            <DropdownMenuItem onSelect={() => setPendingCancel(creditNote)}>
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
        title="Cancel credit note"
        description={`This marks ${pendingCancel?.credit_note_number} as cancelled, reverses its adjustment, and restores the invoice's outstanding balance. This cannot be undone.`}
        confirmLabel="Cancel Credit Note"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => pendingCancel && cancelMutation.mutate(pendingCancel.id)}
      />
    </div>
  );
}
