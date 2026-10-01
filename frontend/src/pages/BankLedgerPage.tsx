import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useSearchParams } from "react-router";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { BankAccountTypeBadge } from "@/features/banking/BankAccountTypeBadge";
import {
  BankLedgerFilters,
  type BankLedgerFiltersValue,
} from "@/features/banking/BankLedgerFilters";
import { BankLedgerSummary } from "@/features/banking/BankLedgerSummary";
import { BankLedgerTable } from "@/features/banking/BankLedgerTable";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { toApiError } from "@/services/apiClient";
import {
  downloadBankLedgerPdf,
  getBankLedger,
  listBankAccounts,
} from "@/services/bankAccountService";

const PAGE_SIZE = 25;

/**
 * Bank Ledger — a read-only statement per bank/cash account, derived from
 * recorded Payment In, Payment Out and Expenses (docs/BANKING_MODULE.md).
 * Balances and the summary come from the backend over the whole selected
 * range; nothing is recalculated here. Opened directly, or from Account
 * Detail's "View Ledger" with ``?account={id}``.
 */
export default function BankLedgerPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [filters, setFilters] = useState<BankLedgerFiltersValue>({
    accountId: Number(searchParams.get("account")) || null,
    fromDate: "",
    toDate: "",
    transactionType: "ALL",
    search: "",
  });
  const [page, setPage] = useState(1);
  const [isDownloading, setIsDownloading] = useState(false);
  const debouncedSearch = useDebouncedValue(filters.search, 300);

  const accountsQuery = useQuery({
    queryKey: ["bank-accounts", "ledger-picker"],
    queryFn: () => listBankAccounts(),
  });

  const handleFiltersChange = (next: BankLedgerFiltersValue) => {
    if (next.accountId !== filters.accountId && next.accountId !== null) {
      setSearchParams({ account: String(next.accountId) }, { replace: true });
    }
    setFilters(next);
    setPage(1);
  };

  const filterParams = {
    from_date: filters.fromDate || undefined,
    to_date: filters.toDate || undefined,
    transaction_type: filters.transactionType === "ALL" ? undefined : filters.transactionType,
    search: debouncedSearch || undefined,
  };

  const ledgerQuery = useQuery({
    queryKey: ["bank-ledger", filters.accountId, filterParams, page],
    queryFn: () =>
      getBankLedger({
        account: filters.accountId!,
        ...filterParams,
        page,
        page_size: PAGE_SIZE,
      }),
    enabled: filters.accountId !== null,
    placeholderData: keepPreviousData,
  });

  const handleDownload = async () => {
    if (filters.accountId === null || !ledgerQuery.data) return;
    setIsDownloading(true);
    try {
      const name = ledgerQuery.data.account.account_name.replace(/[^\w-]+/g, "-");
      await downloadBankLedgerPdf(
        { account: filters.accountId, ...filterParams },
        `bank-ledger-${name}.pdf`,
      );
    } catch (error) {
      toast.error(toApiError(error).message);
    } finally {
      setIsDownloading(false);
    }
  };

  const ledger = ledgerQuery.data;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bank Ledger"
        description="Every recorded money movement for a bank or cash account, with its running balance."
        action={
          ledger && (
            <Button variant="outline" disabled={isDownloading} onClick={handleDownload}>
              <Download className="size-4" />
              Download PDF
            </Button>
          )
        }
      />

      <BankLedgerFilters
        value={filters}
        onChange={handleFiltersChange}
        accounts={accountsQuery.data ?? []}
        isLoadingAccounts={accountsQuery.isLoading}
      />

      {filters.accountId === null ? (
        <EmptyState
          title="Select an account to view its ledger."
          description="Choose a bank or cash account above."
        />
      ) : ledgerQuery.isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, index) => (
            <Skeleton key={index} className="h-12 w-full" />
          ))}
        </div>
      ) : ledgerQuery.isError ? (
        <ErrorState
          message={toApiError(ledgerQuery.error).message}
          onRetry={() => void ledgerQuery.refetch()}
        />
      ) : ledger ? (
        <>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium">{ledger.account.account_name}</span>
            <BankAccountTypeBadge accountType={ledger.account.account_type} />
            {ledger.account.bank_name && (
              <span className="text-muted-foreground">{ledger.account.bank_name}</span>
            )}
            {ledger.account.masked_account_number && (
              <span className="text-muted-foreground">{ledger.account.masked_account_number}</span>
            )}
            {!ledger.account.is_active && <span className="text-muted-foreground">(Inactive)</span>}
          </div>

          <BankLedgerSummary summary={ledger.summary} />

          {ledger.results.length === 0 ? (
            <EmptyState title="No transactions match these filters." />
          ) : (
            <div className={ledgerQuery.isFetching ? "opacity-60 transition-opacity" : undefined}>
              <BankLedgerTable rows={ledger.results} />
              <div className="mt-4">
                <Pagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  count={ledger.count}
                  onPageChange={setPage}
                />
              </div>
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
