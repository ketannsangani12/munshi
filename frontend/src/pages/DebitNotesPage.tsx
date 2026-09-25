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
  DebitNoteFilters,
  DEFAULT_DEBIT_NOTE_FILTERS,
  type DebitNoteFiltersValue,
} from "@/features/debit-notes/DebitNoteFilters";
import {
  DEBIT_NOTE_ROW_TINT_BY_STATUS,
  DebitNoteStatusBadge,
} from "@/features/debit-notes/DebitNoteStatusBadge";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import {
  cancelDebitNote,
  downloadDebitNotePdf,
  duplicateDebitNote,
  listDebitNotes,
} from "@/services/debitNoteService";
import { DEBIT_NOTE_REASON_LABELS } from "@/types/debitNote";
import type { DebitNoteListItem } from "@/types/debitNote";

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

/** Mirrors pages/CreditNotesPage.tsx — see that file for the precedent this follows. */
export default function DebitNotesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<DebitNoteFiltersValue>(DEFAULT_DEBIT_NOTE_FILTERS);
  const [page, setPage] = useState(1);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [pendingCancel, setPendingCancel] = useState<DebitNoteListItem | null>(null);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const handleFiltersChange = (next: DebitNoteFiltersValue) => {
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
    queryKey: ["debit-notes", "list", queryParams],
    queryFn: () => listDebitNotes(queryParams),
    placeholderData: keepPreviousData,
  });

  const duplicateMutation = useMutation({
    mutationFn: (id: number) => duplicateDebitNote(id),
    onSuccess: (newDebitNote) => {
      toast.success(`Duplicated as draft ${newDebitNote.debit_note_number}.`);
      void queryClient.invalidateQueries({ queryKey: ["debit-notes"] });
      navigate(`/debit-notes/${newDebitNote.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (id: number) => cancelDebitNote(id),
    onSuccess: () => {
      toast.success("Debit note cancelled.");
      void queryClient.invalidateQueries({ queryKey: ["debit-notes"] });
      void queryClient.invalidateQueries({ queryKey: ["purchase-bills"] });
      setPendingCancel(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingCancel(null);
    },
  });

  const handleDownloadPdf = async (debitNote: DebitNoteListItem) => {
    setDownloadingId(debitNote.id);
    try {
      await downloadDebitNotePdf(debitNote.id, debitNote.debit_note_number);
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
        title="Debit Notes"
        description="Reduce a supplier's outstanding payable — purchase returns, price adjustments, billing corrections."
        action={
          <Button asChild>
            <Link to="/debit-notes/new">
              <Plus className="size-4" />
              New Debit Note
            </Link>
          </Button>
        }
      />

      <DebitNoteFilters value={filters} onChange={handleFiltersChange} />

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
            title="No debit notes match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No debit notes yet."
            description="Issue your first debit note against a purchase bill to get started."
            action={
              <Button asChild>
                <Link to="/debit-notes/new">
                  <Plus className="size-4" />
                  New Debit Note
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
                  <TableHead>Debit Note No.</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Supplier</TableHead>
                  <TableHead>Purchase Bill</TableHead>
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
                {data?.results.map((debitNote) => (
                  <TableRow
                    key={debitNote.id}
                    className={cn(
                      "cursor-pointer",
                      DEBIT_NOTE_ROW_TINT_BY_STATUS[debitNote.status],
                    )}
                    onClick={() => navigate(`/debit-notes/${debitNote.id}`)}
                  >
                    <TableCell className="font-medium">{debitNote.debit_note_number}</TableCell>
                    <TableCell>{formatDateOnly(debitNote.debit_note_date)}</TableCell>
                    <TableCell className="max-w-40 truncate" title={debitNote.party_name}>
                      {debitNote.party_name}
                    </TableCell>
                    <TableCell>{debitNote.purchase_bill_number}</TableCell>
                    <TableCell>{DEBIT_NOTE_REASON_LABELS[debitNote.reason]}</TableCell>
                    <TableCell>{formatCurrency(debitNote.total_amount)}</TableCell>
                    <TableCell>{formatCurrency(debitNote.adjusted_amount)}</TableCell>
                    <TableCell>{formatCurrency(debitNote.remaining_amount)}</TableCell>
                    <TableCell>
                      <DebitNoteStatusBadge status={debitNote.status} />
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
                            aria-label={`Actions for ${debitNote.debit_note_number}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem
                            onSelect={() => navigate(`/debit-notes/${debitNote.id}`)}
                          >
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          {debitNote.status === "DRAFT" && (
                            <DropdownMenuItem
                              onSelect={() => navigate(`/debit-notes/${debitNote.id}/edit`)}
                            >
                              <Pencil className="size-4" />
                              Edit
                            </DropdownMenuItem>
                          )}
                          <DropdownMenuItem
                            onSelect={() =>
                              window.open(`/debit-notes/${debitNote.id}/print`, "_blank")
                            }
                          >
                            <Printer className="size-4" />
                            Print
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            disabled={downloadingId === debitNote.id}
                            onSelect={() => void handleDownloadPdf(debitNote)}
                          >
                            <Download className="size-4" />
                            Download PDF
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => duplicateMutation.mutate(debitNote.id)}>
                            <Copy className="size-4" />
                            Duplicate
                          </DropdownMenuItem>
                          {debitNote.status !== "DRAFT" && debitNote.status !== "CANCELLED" && (
                            <DropdownMenuItem onSelect={() => setPendingCancel(debitNote)}>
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
        title="Cancel debit note"
        description={`This marks ${pendingCancel?.debit_note_number} as cancelled, reverses its adjustment, and restores the purchase bill's outstanding payable. This cannot be undone.`}
        confirmLabel="Cancel Debit Note"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => pendingCancel && cancelMutation.mutate(pendingCancel.id)}
      />
    </div>
  );
}
