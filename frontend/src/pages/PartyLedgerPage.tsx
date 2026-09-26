import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LedgerBalanceBadge } from "@/features/party-ledger/LedgerBalanceBadge";
import { PartyLedgerFilters, type PartyLedgerFiltersValue } from "@/features/party-ledger/PartyLedgerFilters";
import { toApiError } from "@/services/apiClient";
import { getParty } from "@/services/partyService";
import { getPartyLedgerSummary, listPartyLedgerEntries } from "@/services/partyLedgerService";
import type { PartyListItem } from "@/types/party";
import { LEDGER_ENTRY_ROUTES, type LedgerType } from "@/types/partyLedger";

const PAGE_SIZE = 25;

function formatCurrency(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function formatDateOnly(iso: string | null): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(iso));
}

function defaultLedgerType(party: PartyListItem | undefined): LedgerType {
  if (!party) return "CUSTOMER";
  return party.party_type === "SUPPLIER" ? "SUPPLIER" : "CUSTOMER";
}

const DEFAULT_FILTERS: PartyLedgerFiltersValue = {
  partyId: null,
  ledgerType: "CUSTOMER",
  dateFrom: "",
  dateTo: "",
  transactionType: "ALL",
  search: "",
};

/**
 * Party Ledger — a derived, read-only view built from Sales Invoices,
 * Payment In, Credit Notes, Purchase Bills, Payment Out and Debit Notes
 * (see docs/PARTY_LEDGER_MODULE.md), never a second stored accounting
 * system. Reachable directly at /party-ledger, or with a party preselected
 * via /party-ledger?party={id} (see PartyDetailPage's "View Ledger" action).
 */
export default function PartyLedgerPage() {
  const [searchParams] = useSearchParams();
  const preselectedPartyId = Number(searchParams.get("party")) || null;

  const [filters, setFilters] = useState<PartyLedgerFiltersValue>({
    ...DEFAULT_FILTERS,
    partyId: preselectedPartyId,
  });
  const [selectedParty, setSelectedParty] = useState<PartyListItem | null>(null);
  const [page, setPage] = useState(1);

  const partyDetailQuery = useQuery({
    queryKey: ["parties", "detail", filters.partyId],
    queryFn: () => getParty(filters.partyId!),
    enabled: filters.partyId !== null && selectedParty === null,
  });

  const party = selectedParty ?? partyDetailQuery.data ?? null;

  // A CUSTOMER-only/SUPPLIER-only party only ever has one valid
  // perspective — derived at render time (never via setState-in-effect)
  // so a stale ledgerType from a previously-selected BOTH party can never
  // linger (spec §8/§22). filters.ledgerType itself only matters once the
  // party actually is BOTH, where the user's toggle choice is authoritative.
  const effectiveLedgerType = party && party.party_type !== "BOTH" ? defaultLedgerType(party) : filters.ledgerType;

  const handlePartyChange = (partyId: number | null, nextParty: PartyListItem | null) => {
    setSelectedParty(nextParty);
    setFilters({ ...DEFAULT_FILTERS, partyId, ledgerType: defaultLedgerType(nextParty ?? undefined) });
    setPage(1);
  };

  const handleFiltersChange = (next: PartyLedgerFiltersValue) => {
    setFilters(next);
    setPage(1);
  };

  const summaryParams = {
    ledger_type: effectiveLedgerType,
    from_date: filters.dateFrom || undefined,
    to_date: filters.dateTo || undefined,
  };

  const summaryQuery = useQuery({
    queryKey: ["party-ledger", "summary", filters.partyId, summaryParams],
    queryFn: () => getPartyLedgerSummary(filters.partyId!, summaryParams),
    enabled: filters.partyId !== null,
  });

  const entriesParams = {
    ...summaryParams,
    transaction_type: filters.transactionType === "ALL" ? undefined : filters.transactionType,
    search: filters.search || undefined,
    page,
    page_size: PAGE_SIZE,
  };

  const entriesQuery = useQuery({
    queryKey: ["party-ledger", "entries", filters.partyId, entriesParams],
    queryFn: () => listPartyLedgerEntries(filters.partyId!, entriesParams),
    enabled: filters.partyId !== null,
    placeholderData: keepPreviousData,
  });

  const isCustomer = effectiveLedgerType === "CUSTOMER";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Party Ledger"
        description="Chronological financial activity for a customer or supplier, derived from their invoices, bills, payments and notes."
      />

      <PartyLedgerFilters
        value={{ ...filters, ledgerType: effectiveLedgerType }}
        onChange={handleFiltersChange}
        onPartyChange={handlePartyChange}
        showLedgerTypeToggle={party?.party_type === "BOTH"}
        partyName={party?.name}
      />

      {filters.partyId === null ? (
        <EmptyState
          title="Select a party to view their ledger."
          description="Search for a customer or supplier above."
        />
      ) : (
        <>
          {summaryQuery.data && (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <Card>
                <CardContent className="pt-6">
                  <p className="text-muted-foreground text-xs">Opening Balance</p>
                  <p className="text-xl font-semibold">{formatCurrency(summaryQuery.data.opening_balance)}</p>
                  <LedgerBalanceBadge label={summaryQuery.data.opening_balance_label} />
                </CardContent>
              </Card>
              <Card>
                <CardContent className="pt-6">
                  <p className="text-muted-foreground text-xs">
                    {isCustomer ? "Total Sales" : "Total Purchases"}
                  </p>
                  <p className="text-xl font-semibold">
                    {formatCurrency(
                      (isCustomer
                        ? summaryQuery.data.total_sales_invoices
                        : summaryQuery.data.total_purchase_bills) ?? "0",
                    )}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="pt-6">
                  <p className="text-muted-foreground text-xs">Total Payments</p>
                  <p className="text-xl font-semibold">
                    {formatCurrency(
                      (isCustomer
                        ? summaryQuery.data.total_payments_in
                        : summaryQuery.data.total_payments_out) ?? "0",
                    )}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="pt-6">
                  <p className="text-muted-foreground text-xs">
                    {isCustomer ? "Total Credit Notes" : "Total Debit Notes"}
                  </p>
                  <p className="text-xl font-semibold">
                    {formatCurrency(
                      (isCustomer
                        ? summaryQuery.data.total_credit_notes
                        : summaryQuery.data.total_debit_notes) ?? "0",
                    )}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="pt-6">
                  <p className="text-muted-foreground text-xs">
                    Closing {isCustomer ? "Receivable" : "Payable"}
                  </p>
                  <p className="text-xl font-semibold">{formatCurrency(summaryQuery.data.closing_balance)}</p>
                  <LedgerBalanceBadge label={summaryQuery.data.closing_balance_label} />
                </CardContent>
              </Card>
            </div>
          )}

          {entriesQuery.isLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 5 }).map((_, index) => (
                <Skeleton key={index} className="h-12 w-full" />
              ))}
            </div>
          ) : entriesQuery.isError ? (
            <ErrorState
              message={toApiError(entriesQuery.error).message}
              onRetry={() => void entriesQuery.refetch()}
            />
          ) : entriesQuery.data && entriesQuery.data.results.length === 0 ? (
            <EmptyState
              title="No transactions found for this party and date range."
              description="Try a different date range or clear the filters."
            />
          ) : (
            <div className={entriesQuery.isFetching ? "opacity-60 transition-opacity" : undefined}>
              <div className="overflow-hidden rounded-lg border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Date</TableHead>
                      <TableHead>Transaction</TableHead>
                      <TableHead>Reference</TableHead>
                      <TableHead>Debit</TableHead>
                      <TableHead>Credit</TableHead>
                      <TableHead>Balance</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {entriesQuery.data?.results.map((entry) => {
                      const routePrefix = LEDGER_ENTRY_ROUTES[entry.reference_type];
                      return (
                        <TableRow key={entry.id}>
                          <TableCell>{formatDateOnly(entry.transaction_date)}</TableCell>
                          <TableCell>
                            <div className="font-medium">{entry.entry_type_display}</div>
                            <div className="text-muted-foreground text-xs">{entry.description}</div>
                          </TableCell>
                          <TableCell>
                            {routePrefix && entry.reference_id ? (
                              <Link
                                to={`${routePrefix}/${entry.reference_id}`}
                                className="text-primary hover:underline"
                              >
                                {entry.transaction_number}
                              </Link>
                            ) : (
                              entry.transaction_number || "—"
                            )}
                          </TableCell>
                          <TableCell>
                            {Number(entry.debit_amount) > 0 ? formatCurrency(entry.debit_amount) : "—"}
                          </TableCell>
                          <TableCell>
                            {Number(entry.credit_amount) > 0 ? formatCurrency(entry.credit_amount) : "—"}
                          </TableCell>
                          <TableCell className="font-medium whitespace-nowrap">
                            {formatCurrency(entry.balance)}{" "}
                            <span className="text-muted-foreground text-xs">{entry.balance_label}</span>
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>

              {entriesQuery.data && (
                <div className="mt-4">
                  <Pagination
                    page={page}
                    pageSize={PAGE_SIZE}
                    count={entriesQuery.data.count}
                    onPageChange={setPage}
                  />
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
