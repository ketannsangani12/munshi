import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, Navigate, useParams } from "react-router";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { AgingBreakdownTable } from "@/features/receivables/AgingBreakdownTable";
import { AGING_ROW_TINT_BY_BUCKET, AgingBucketBadge } from "@/features/receivables/AgingBucketBadge";
import { AgingSummaryCards } from "@/features/receivables/AgingSummaryCards";
import {
  ReceivableFilters,
  type ReceivableFiltersValue,
} from "@/features/receivables/ReceivableFilters";
import { cn, todayIso } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { getParty } from "@/services/partyService";
import { getReceivableSummary, listReceivables } from "@/services/receivablePayableService";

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

const DEFAULT_FILTERS: Omit<ReceivableFiltersValue, "customerId" | "asOfDate"> = {
  dueStatus: "ALL",
  agingBucket: "ALL",
  dateFrom: "",
  dateTo: "",
  search: "",
};

/**
 * Spec §17/§39 — one customer's Receivable detail: summary cards, aging
 * breakdown, and their open Sales Invoices. Reached from the Receivables
 * dashboard's "View" action or from Party Detail's "View Receivables".
 */
export default function ReceivableCustomerDetailPage() {
  const { partyId } = useParams<{ partyId: string }>();
  const numericPartyId = Number(partyId);

  const [filters, setFilters] = useState<ReceivableFiltersValue>({
    customerId: numericPartyId,
    asOfDate: todayIso(),
    ...DEFAULT_FILTERS,
  });
  const [page, setPage] = useState(1);

  const handleFiltersChange = (next: ReceivableFiltersValue) => {
    setFilters({ ...next, asOfDate: next.asOfDate || todayIso() });
    setPage(1);
  };

  const partyQuery = useQuery({
    queryKey: ["parties", "detail", numericPartyId],
    queryFn: () => getParty(numericPartyId),
    enabled: Number.isFinite(numericPartyId),
  });

  const summaryQuery = useQuery({
    queryKey: ["receivables", "summary", numericPartyId, filters.asOfDate],
    queryFn: () =>
      getReceivableSummary({ customer: numericPartyId, as_of_date: filters.asOfDate }),
    enabled: Number.isFinite(numericPartyId),
  });

  const invoicesParams = {
    customer: numericPartyId,
    as_of_date: filters.asOfDate,
    due_status: filters.dueStatus === "ALL" ? undefined : filters.dueStatus,
    aging_bucket: filters.agingBucket === "ALL" ? undefined : filters.agingBucket,
    from_date: filters.dateFrom || undefined,
    to_date: filters.dateTo || undefined,
    search: filters.search || undefined,
    page,
    page_size: PAGE_SIZE,
  };

  const invoicesQuery = useQuery({
    queryKey: ["receivables", "list", invoicesParams],
    queryFn: () => listReceivables(invoicesParams),
    enabled: Number.isFinite(numericPartyId),
    placeholderData: keepPreviousData,
  });

  if (!Number.isFinite(numericPartyId)) {
    return <Navigate to="/receivables" replace />;
  }

  if (partyQuery.isLoading) {
    return <LoadingState label="Loading customer..." />;
  }

  if (partyQuery.isError || !partyQuery.data) {
    return (
      <ErrorState
        message={toApiError(partyQuery.error).message}
        onRetry={() => void partyQuery.refetch()}
      />
    );
  }

  const party = partyQuery.data;

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-foreground text-2xl font-semibold tracking-tight">{party.name}</h1>
        <p className="text-muted-foreground text-sm">
          {[party.contact_person, party.phone].filter(Boolean).join(" · ") || "Receivables"}
        </p>
      </div>

      {summaryQuery.data && (
        <AgingSummaryCards
          totalLabel="Total Outstanding"
          total={summaryQuery.data.total_receivable}
          notDue={summaryQuery.data.not_due}
          dueToday={summaryQuery.data.due_today}
          overdue={summaryQuery.data.overdue}
        />
      )}

      {summaryQuery.data && (
        <Card>
          <CardHeader>
            <CardTitle>Aging Breakdown</CardTitle>
          </CardHeader>
          <CardContent>
            <AgingBreakdownTable
              notDue={summaryQuery.data.not_due}
              dueToday={summaryQuery.data.due_today}
              buckets={{
                NOT_DUE: summaryQuery.data.not_due,
                DUE_TODAY: summaryQuery.data.due_today,
                OVERDUE_1_30: summaryQuery.data.overdue_1_30,
                OVERDUE_31_60: summaryQuery.data.overdue_31_60,
                OVERDUE_61_90: summaryQuery.data.overdue_61_90,
                OVERDUE_91_180: summaryQuery.data.overdue_91_180,
                OVERDUE_180_PLUS: summaryQuery.data.overdue_180_plus,
              }}
              total={summaryQuery.data.total_receivable}
            />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Open Invoices</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <ReceivableFilters value={filters} onChange={handleFiltersChange} showCustomerFilter={false} />

          {invoicesQuery.isLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 5 }).map((_, index) => (
                <Skeleton key={index} className="h-10 w-full" />
              ))}
            </div>
          ) : invoicesQuery.isError ? (
            <ErrorState
              message={toApiError(invoicesQuery.error).message}
              onRetry={() => void invoicesQuery.refetch()}
            />
          ) : invoicesQuery.data && invoicesQuery.data.results.length === 0 ? (
            <EmptyState title="No outstanding customer invoices found." />
          ) : (
            <div className={invoicesQuery.isFetching ? "opacity-60 transition-opacity" : undefined}>
              <div className="overflow-x-auto rounded-lg border">
                <Table className="min-w-[960px]">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Invoice</TableHead>
                      <TableHead>Invoice Date</TableHead>
                      <TableHead>Due Date</TableHead>
                      <TableHead>Invoice Total</TableHead>
                      <TableHead>Paid</TableHead>
                      <TableHead>Credit Notes</TableHead>
                      <TableHead>Outstanding</TableHead>
                      <TableHead>Days Overdue</TableHead>
                      <TableHead>Aging Bucket</TableHead>
                      <TableHead>Status</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {invoicesQuery.data?.results.map((row) => (
                      <TableRow key={row.id} className={cn(AGING_ROW_TINT_BY_BUCKET[row.aging_bucket])}>
                        <TableCell>
                          <Link
                            to={`/sales/invoices/${row.id}`}
                            className="text-primary font-medium hover:underline"
                          >
                            {row.invoice_number}
                          </Link>
                        </TableCell>
                        <TableCell>{formatDateOnly(row.invoice_date)}</TableCell>
                        <TableCell>{formatDateOnly(row.due_date)}</TableCell>
                        <TableCell>{formatCurrency(row.invoice_total)}</TableCell>
                        <TableCell>{formatCurrency(row.paid_amount)}</TableCell>
                        <TableCell>{formatCurrency(row.credited_amount)}</TableCell>
                        <TableCell className="font-medium">{formatCurrency(row.outstanding)}</TableCell>
                        <TableCell>{row.days_overdue > 0 ? `${row.days_overdue} days` : "—"}</TableCell>
                        <TableCell>
                          <AgingBucketBadge bucket={row.aging_bucket} />
                        </TableCell>
                        <TableCell>{row.status_display}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              {invoicesQuery.data && (
                <div className="mt-4">
                  <Pagination
                    page={page}
                    pageSize={PAGE_SIZE}
                    count={invoicesQuery.data.count}
                    onPageChange={setPage}
                  />
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
