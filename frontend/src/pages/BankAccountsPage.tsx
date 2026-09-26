import { useMemo, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, MoreHorizontal, Pencil, Plus, Power, PowerOff, Wallet } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
  BankAccountFilters,
  DEFAULT_BANK_ACCOUNT_FILTERS,
  type BankAccountFiltersValue,
} from "@/features/banking/BankAccountFilters";
import { BankAccountStatusBadge } from "@/features/banking/BankAccountStatusBadge";
import { BankAccountTypeBadge } from "@/features/banking/BankAccountTypeBadge";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { toApiError } from "@/services/apiClient";
import { listBankAccounts, updateBankAccount } from "@/services/bankAccountService";
import type { BankAccountListItem } from "@/types/bankAccount";

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function SummaryCard({ title, value }: { title: string; value: string }) {
  return (
    <Card>
      <CardContent className="flex items-center justify-between p-4">
        <div>
          <p className="text-muted-foreground text-xs">{title}</p>
          <p className="text-foreground mt-1 text-xl font-semibold">{value}</p>
        </div>
        <div className="bg-muted flex size-9 items-center justify-center rounded-full">
          <Wallet className="text-muted-foreground size-4" />
        </div>
      </CardContent>
    </Card>
  );
}

export default function BankAccountsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<BankAccountFiltersValue>(DEFAULT_BANK_ACCOUNT_FILTERS);
  const [pendingToggle, setPendingToggle] = useState<BankAccountListItem | null>(null);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const queryParams = {
    search: debouncedSearch || undefined,
    account_type: filters.accountType === "ALL" ? undefined : filters.accountType,
    is_active: filters.status === "ALL" ? undefined : filters.status === "ACTIVE",
  };

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["bank-accounts", "list", queryParams],
    queryFn: () => listBankAccounts(queryParams),
    placeholderData: keepPreviousData,
  });

  // Always computed from every active account regardless of the current
  // filters — the summary cards describe the company's real financial
  // position, not just the currently filtered/searched subset.
  const { data: allActiveAccounts } = useQuery({
    queryKey: ["bank-accounts", "list", { is_active: true }],
    queryFn: () => listBankAccounts({ is_active: true }),
  });

  const totals = useMemo(() => {
    const accounts = allActiveAccounts ?? [];
    const bank = accounts
      .filter((a) => a.account_type === "BANK")
      .reduce((sum, a) => sum + Number(a.current_balance), 0);
    const cash = accounts
      .filter((a) => a.account_type === "CASH")
      .reduce((sum, a) => sum + Number(a.current_balance), 0);
    return { bank, cash, total: bank + cash };
  }, [allActiveAccounts]);

  const toggleActiveMutation = useMutation({
    mutationFn: (account: BankAccountListItem) =>
      updateBankAccount(account.id, { is_active: !account.is_active }),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active ? "Account activated successfully." : "Account deactivated successfully.",
      );
      void queryClient.invalidateQueries({ queryKey: ["bank-accounts"] });
      setPendingToggle(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingToggle(null);
    },
  });

  const hasFilters =
    filters.search !== "" || filters.accountType !== "ALL" || filters.status !== "ALL";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Banking"
        description="Manage bank and cash accounts."
        action={
          <Button asChild>
            <Link to="/banking/accounts/new">
              <Plus className="size-4" />
              Add Account
            </Link>
          </Button>
        }
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <SummaryCard title="Total Bank Balance" value={formatCurrency(String(totals.bank))} />
        <SummaryCard title="Cash in Hand" value={formatCurrency(String(totals.cash))} />
        <SummaryCard title="Total Available" value={formatCurrency(String(totals.total))} />
      </div>

      <BankAccountFilters value={filters} onChange={setFilters} />

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, index) => (
            <Skeleton key={index} className="h-12 w-full" />
          ))}
        </div>
      ) : isError ? (
        <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />
      ) : data && data.length === 0 ? (
        hasFilters ? (
          <EmptyState
            title="No accounts match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No accounts found."
            description="Add your first bank or cash account to get started."
            action={
              <Button asChild>
                <Link to="/banking/accounts/new">
                  <Plus className="size-4" />
                  Add Account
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
                  <TableHead>Account Name</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Bank Name</TableHead>
                  <TableHead>Account Number</TableHead>
                  <TableHead className="whitespace-normal">Opening Balance</TableHead>
                  <TableHead className="whitespace-normal">Current Balance</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="bg-background sticky right-0 border-l text-right">
                    Actions
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.map((account) => (
                  <TableRow
                    key={account.id}
                    className="cursor-pointer"
                    onClick={() => navigate(`/banking/accounts/${account.id}`)}
                  >
                    <TableCell
                      className="max-w-48 truncate font-medium"
                      title={account.account_name}
                    >
                      {account.account_name}
                    </TableCell>
                    <TableCell>
                      <BankAccountTypeBadge accountType={account.account_type} />
                    </TableCell>
                    <TableCell>{account.bank_name || "—"}</TableCell>
                    <TableCell className="font-mono text-xs">
                      {account.account_number_masked || "—"}
                    </TableCell>
                    <TableCell>{formatCurrency(account.opening_balance)}</TableCell>
                    <TableCell className="font-medium">
                      {formatCurrency(account.current_balance)}
                    </TableCell>
                    <TableCell>
                      <BankAccountStatusBadge isActive={account.is_active} />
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
                            aria-label={`Actions for ${account.account_name}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem
                            onSelect={() => navigate(`/banking/accounts/${account.id}`)}
                          >
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            onSelect={() => navigate(`/banking/accounts/${account.id}/edit`)}
                          >
                            <Pencil className="size-4" />
                            Edit
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => setPendingToggle(account)}>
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
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={pendingToggle !== null}
        onOpenChange={(open) => !open && setPendingToggle(null)}
        title={pendingToggle?.is_active ? "Deactivate account" : "Activate account"}
        description={
          pendingToggle?.is_active
            ? `Are you sure you want to deactivate ${pendingToggle?.account_name}? It will no longer appear in account selection lists.`
            : `Are you sure you want to activate ${pendingToggle?.account_name}?`
        }
        confirmLabel={pendingToggle?.is_active ? "Deactivate" : "Activate"}
        variant={pendingToggle?.is_active ? "destructive" : "default"}
        isLoading={toggleActiveMutation.isPending}
        onConfirm={() => pendingToggle && toggleActiveMutation.mutate(pendingToggle)}
      />
    </div>
  );
}
