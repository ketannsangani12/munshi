import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Copy, Download, Eye, FolderCog, MoreHorizontal, Pencil, Plus, Printer } from "lucide-react";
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
  DEFAULT_EXPENSE_FILTERS,
  ExpenseFilters,
  type ExpenseFiltersValue,
} from "@/features/expenses/ExpenseFilters";
import { ExpenseCategoryManagerDialog } from "@/features/expenses/ExpenseCategoryManagerDialog";
import { EXPENSE_ROW_TINT_BY_STATUS, ExpenseStatusBadge } from "@/features/expenses/ExpenseStatusBadge";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import {
  cancelExpense,
  downloadExpensePdf,
  duplicateExpense,
  listExpenses,
} from "@/services/expenseService";
import { PAYMENT_MODE_LABELS } from "@/types/payment";
import type { ExpenseListItem } from "@/types/expense";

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
export default function ExpensesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<ExpenseFiltersValue>(DEFAULT_EXPENSE_FILTERS);
  const [page, setPage] = useState(1);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [pendingCancel, setPendingCancel] = useState<ExpenseListItem | null>(null);
  const [managingCategories, setManagingCategories] = useState(false);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const handleFiltersChange = (next: ExpenseFiltersValue) => {
    setFilters(next);
    setPage(1);
  };

  const queryParams = {
    search: debouncedSearch || undefined,
    status: filters.status === "ALL" ? undefined : filters.status,
    category: filters.categoryId || undefined,
    party: filters.partyId ?? undefined,
    payment_mode: filters.paymentMode === "ALL" ? undefined : filters.paymentMode,
    date_from: filters.dateFrom || undefined,
    date_to: filters.dateTo || undefined,
    page,
    page_size: PAGE_SIZE,
  };

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["expenses", "list", queryParams],
    queryFn: () => listExpenses(queryParams),
    placeholderData: keepPreviousData,
  });

  const duplicateMutation = useMutation({
    mutationFn: (id: number) => duplicateExpense(id),
    onSuccess: (newExpense) => {
      toast.success(`Duplicated as draft ${newExpense.expense_number}.`);
      void queryClient.invalidateQueries({ queryKey: ["expenses"] });
      navigate(`/expenses/${newExpense.id}/edit`);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (id: number) => cancelExpense(id),
    onSuccess: () => {
      toast.success("Expense cancelled.");
      void queryClient.invalidateQueries({ queryKey: ["expenses"] });
      setPendingCancel(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingCancel(null);
    },
  });

  const handleDownloadPdf = async (expense: ExpenseListItem) => {
    setDownloadingId(expense.id);
    try {
      await downloadExpensePdf(expense.id, expense.expense_number);
    } catch (downloadError) {
      toast.error(toApiError(downloadError).message);
    } finally {
      setDownloadingId(null);
    }
  };

  const hasFilters =
    filters.search !== "" ||
    filters.status !== "ALL" ||
    filters.categoryId !== 0 ||
    filters.partyId !== null ||
    filters.paymentMode !== "ALL" ||
    filters.dateFrom !== "" ||
    filters.dateTo !== "";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Expenses"
        description="Day-to-day business expenses outside of purchases."
        action={
          <div className="flex items-center gap-2">
            <Button variant="outline" onClick={() => setManagingCategories(true)}>
              <FolderCog className="size-4" />
              Categories
            </Button>
            <Button asChild>
              <Link to="/expenses/new">
                <Plus className="size-4" />
                New Expense
              </Link>
            </Button>
          </div>
        }
      />

      <ExpenseFilters value={filters} onChange={handleFiltersChange} />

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
            title="No expenses match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No expenses recorded yet."
            description="Record your first business expense to get started."
            action={
              <Button asChild>
                <Link to="/expenses/new">
                  <Plus className="size-4" />
                  New Expense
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
                  <TableHead>Expense No.</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Category</TableHead>
                  <TableHead>Party</TableHead>
                  <TableHead>Payment Mode</TableHead>
                  <TableHead>Amount</TableHead>
                  <TableHead>Tax</TableHead>
                  <TableHead>Total</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="bg-background sticky right-0 border-l text-right">
                    Actions
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.results.map((expense) => (
                  <TableRow
                    key={expense.id}
                    className={cn("cursor-pointer", EXPENSE_ROW_TINT_BY_STATUS[expense.status])}
                    onClick={() => navigate(`/expenses/${expense.id}`)}
                  >
                    <TableCell className="font-medium">{expense.expense_number}</TableCell>
                    <TableCell>{formatDateOnly(expense.expense_date)}</TableCell>
                    <TableCell>{expense.category_name}</TableCell>
                    <TableCell className="max-w-40 truncate" title={expense.party_name}>
                      {expense.party_name || "—"}
                    </TableCell>
                    <TableCell>{PAYMENT_MODE_LABELS[expense.payment_mode]}</TableCell>
                    <TableCell>{formatCurrency(expense.amount)}</TableCell>
                    <TableCell>{formatCurrency(expense.tax_amount)}</TableCell>
                    <TableCell>{formatCurrency(expense.total_amount)}</TableCell>
                    <TableCell>
                      <ExpenseStatusBadge status={expense.status} />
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
                            aria-label={`Actions for ${expense.expense_number}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onSelect={() => navigate(`/expenses/${expense.id}`)}>
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          {expense.status === "DRAFT" && (
                            <DropdownMenuItem
                              onSelect={() => navigate(`/expenses/${expense.id}/edit`)}
                            >
                              <Pencil className="size-4" />
                              Edit
                            </DropdownMenuItem>
                          )}
                          <DropdownMenuItem
                            onSelect={() => window.open(`/expenses/${expense.id}/print`, "_blank")}
                          >
                            <Printer className="size-4" />
                            Print
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            disabled={downloadingId === expense.id}
                            onSelect={() => void handleDownloadPdf(expense)}
                          >
                            <Download className="size-4" />
                            Download PDF
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => duplicateMutation.mutate(expense.id)}>
                            <Copy className="size-4" />
                            Duplicate
                          </DropdownMenuItem>
                          {expense.status === "RECORDED" && (
                            <DropdownMenuItem onSelect={() => setPendingCancel(expense)}>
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
        title="Cancel expense"
        description={`This marks ${pendingCancel?.expense_number} as cancelled. It will be kept for record-keeping but will no longer count toward expense totals. This cannot be undone.`}
        confirmLabel="Cancel Expense"
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => pendingCancel && cancelMutation.mutate(pendingCancel.id)}
      />

      <ExpenseCategoryManagerDialog open={managingCategories} onOpenChange={setManagingCategories} />
    </div>
  );
}
