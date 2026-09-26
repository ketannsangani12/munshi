import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Power, PowerOff, Trash2 } from "lucide-react";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { BankAccountStatusBadge } from "@/features/banking/BankAccountStatusBadge";
import { BankAccountTypeBadge } from "@/features/banking/BankAccountTypeBadge";
import { toApiError } from "@/services/apiClient";
import {
  deleteBankAccount,
  getBankAccount,
  getBankAccountSummary,
  getBankAccountTransactions,
  updateBankAccount,
} from "@/services/bankAccountService";
import { TRANSACTION_DETAIL_ROUTES, type BankAccountTransactionType } from "@/types/bankAccount";

const PAGE_SIZE = 20;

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

function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(iso),
  );
}

interface InfoFieldProps {
  label: string;
  value?: string;
}

function InfoField({ label, value }: InfoFieldProps) {
  return (
    <div>
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className="text-foreground text-sm">{value || "—"}</p>
    </div>
  );
}

function SummaryCard({ title, value }: { title: string; value: string }) {
  return (
    <Card>
      <CardContent className="p-4">
        <p className="text-muted-foreground text-xs">{title}</p>
        <p className="text-foreground mt-1 text-xl font-semibold">{value}</p>
      </CardContent>
    </Card>
  );
}

const TRANSACTION_TYPE_OPTIONS: { value: BankAccountTransactionType | "ALL"; label: string }[] = [
  { value: "ALL", label: "All Types" },
  { value: "PAYMENT_IN", label: "Payment In" },
  { value: "PAYMENT_OUT", label: "Payment Out" },
  { value: "EXPENSE", label: "Expense" },
];

type ConfirmAction = "toggle" | "delete" | null;

export default function BankAccountDetailPage() {
  const { id } = useParams<{ id: string }>();
  const accountId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [transactionType, setTransactionType] = useState<BankAccountTransactionType | "ALL">("ALL");
  const [page, setPage] = useState(1);

  const {
    data: account,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["bank-accounts", "detail", accountId],
    queryFn: () => getBankAccount(accountId),
    enabled: Number.isFinite(accountId),
  });

  const summaryParams = { from_date: fromDate || undefined, to_date: toDate || undefined };
  const { data: summary } = useQuery({
    queryKey: ["bank-accounts", "summary", accountId, summaryParams],
    queryFn: () => getBankAccountSummary(accountId, summaryParams),
    enabled: Number.isFinite(accountId),
  });

  const transactionParams = {
    from_date: fromDate || undefined,
    to_date: toDate || undefined,
    transaction_type: transactionType === "ALL" ? undefined : transactionType,
    page,
    page_size: PAGE_SIZE,
  };
  const { data: transactions, isLoading: isLoadingTransactions } = useQuery({
    queryKey: ["bank-accounts", "transactions", accountId, transactionParams],
    queryFn: () => getBankAccountTransactions(accountId, transactionParams),
    enabled: Number.isFinite(accountId),
    placeholderData: keepPreviousData,
  });

  const toggleActiveMutation = useMutation({
    mutationFn: () => updateBankAccount(accountId, { is_active: !account?.is_active }),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active ? "Account activated successfully." : "Account deactivated successfully.",
      );
      void queryClient.invalidateQueries({ queryKey: ["bank-accounts"] });
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteBankAccount(accountId),
    onSuccess: () => {
      toast.success("Account deleted successfully.");
      void queryClient.invalidateQueries({ queryKey: ["bank-accounts"] });
      navigate("/banking/accounts");
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  if (!Number.isFinite(accountId)) {
    return <Navigate to="/banking/accounts" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading account..." />;
  }

  if (isError || !account) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const handleFilterChange = (
    next: Partial<{ fromDate: string; toDate: string; type: typeof transactionType }>,
  ) => {
    if (next.fromDate !== undefined) setFromDate(next.fromDate);
    if (next.toDate !== undefined) setToDate(next.toDate);
    if (next.type !== undefined) setTransactionType(next.type);
    setPage(1);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">
            {account.account_name}
          </h1>
          <div className="flex items-center gap-2">
            <BankAccountTypeBadge accountType={account.account_type} />
            <BankAccountStatusBadge isActive={account.is_active} />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={() => navigate(`/banking/accounts/${account.id}/edit`)}
          >
            <Pencil className="size-4" />
            Edit
          </Button>
          <Button variant="outline" onClick={() => setConfirmAction("toggle")}>
            {account.is_active ? (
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
          </Button>
          <Button variant="destructive" onClick={() => setConfirmAction("delete")}>
            <Trash2 className="size-4" />
            Delete
          </Button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <SummaryCard
          title="Opening Balance"
          value={formatCurrency(summary?.opening_balance ?? account.opening_balance)}
        />
        <SummaryCard
          title="Total Money In"
          value={formatCurrency(summary?.total_money_in ?? "0")}
        />
        <SummaryCard
          title="Total Money Out"
          value={formatCurrency(summary?.total_money_out ?? "0")}
        />
        <SummaryCard
          title="Current Balance"
          value={formatCurrency(summary?.closing_balance ?? account.current_balance)}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Account Information</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <InfoField
            label="Account Type"
            value={account.account_type === "BANK" ? "Bank" : "Cash"}
          />
          {account.account_type === "BANK" && (
            <>
              <InfoField label="Bank Name" value={account.bank_name} />
              <InfoField label="Account Number" value={account.account_number_masked} />
              <InfoField label="IFSC Code" value={account.ifsc_code} />
              <InfoField label="Branch" value={account.branch_name} />
            </>
          )}
          <InfoField
            label="Opening Balance Date"
            value={
              account.opening_balance_date
                ? formatDateOnly(account.opening_balance_date)
                : undefined
            }
          />
        </CardContent>
        {account.notes && (
          <CardContent className="pt-0">
            <Separator className="mb-4" />
            <InfoField label="Notes" value={account.notes} />
          </CardContent>
        )}
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Recent Transactions</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="space-y-2">
              <Label>From Date</Label>
              <DatePicker value={fromDate} onChange={(v) => handleFilterChange({ fromDate: v })} />
            </div>
            <div className="space-y-2">
              <Label>To Date</Label>
              <DatePicker value={toDate} onChange={(v) => handleFilterChange({ toDate: v })} />
            </div>
            <div className="space-y-2">
              <Label>Transaction Type</Label>
              <Select
                value={transactionType}
                onValueChange={(v) =>
                  handleFilterChange({ type: v as BankAccountTransactionType | "ALL" })
                }
              >
                <SelectTrigger className="sm:w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {TRANSACTION_TYPE_OPTIONS.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          {isLoadingTransactions ? (
            <div className="space-y-2">
              {Array.from({ length: 4 }).map((_, index) => (
                <Skeleton key={index} className="h-10 w-full" />
              ))}
            </div>
          ) : transactions && transactions.results.length === 0 ? (
            <EmptyState title="No transactions in this range." />
          ) : (
            <>
              <div className="overflow-x-auto rounded-lg border">
                <Table className="min-w-[700px]">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Date</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead>Reference</TableHead>
                      <TableHead className="text-right">Money In</TableHead>
                      <TableHead className="text-right">Money Out</TableHead>
                      <TableHead className="text-right">Balance</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {transactions?.results.map((row) => {
                      const route =
                        row.reference_id !== null
                          ? TRANSACTION_DETAIL_ROUTES[row.reference_type]?.(row.reference_id)
                          : undefined;
                      return (
                        <TableRow
                          key={row.id}
                          className={route ? "cursor-pointer" : undefined}
                          onClick={() => route && navigate(route)}
                        >
                          <TableCell>
                            {row.transaction_date ? formatDateOnly(row.transaction_date) : "—"}
                          </TableCell>
                          <TableCell>{row.entry_type_display}</TableCell>
                          <TableCell className="font-medium">
                            {row.transaction_number || "—"}
                          </TableCell>
                          <TableCell className="text-right">
                            {Number(row.money_in) > 0 ? formatCurrency(row.money_in) : "—"}
                          </TableCell>
                          <TableCell className="text-right">
                            {Number(row.money_out) > 0 ? formatCurrency(row.money_out) : "—"}
                          </TableCell>
                          <TableCell className="text-right font-medium">
                            {formatCurrency(row.balance)}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>

              {transactions && (
                <Pagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  count={transactions.count}
                  onPageChange={setPage}
                />
              )}

              <p className="text-muted-foreground text-xs">
                This is a preview of recent transactions, not the full Bank Ledger report.
              </p>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Metadata</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <InfoField label="Created By" value={account.created_by_name} />
            <InfoField label="Created" value={formatDateTime(account.created_at)} />
            <InfoField label="Last Updated" value={formatDateTime(account.updated_at)} />
          </div>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={confirmAction === "toggle"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title={account.is_active ? "Deactivate account" : "Activate account"}
        description={
          account.is_active
            ? `Are you sure you want to deactivate ${account.account_name}? It will no longer appear in account selection lists.`
            : `Are you sure you want to activate ${account.account_name}?`
        }
        confirmLabel={account.is_active ? "Deactivate" : "Activate"}
        variant={account.is_active ? "destructive" : "default"}
        isLoading={toggleActiveMutation.isPending}
        onConfirm={() => toggleActiveMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "delete"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Delete account"
        description={`Are you sure you want to permanently delete ${account.account_name}? This cannot be undone. Accounts with transaction history cannot be deleted — deactivate instead.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}
