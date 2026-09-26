import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Eye } from "lucide-react";
import { useNavigate } from "react-router";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { AgingSummaryCards } from "@/features/receivables/AgingSummaryCards";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { todayIso } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { getReceivableSummary, listReceivableCustomers } from "@/services/receivablePayableService";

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

/**
 * Receivables dashboard — company-wide aging summary (spec §6) plus a
 * customer-wise outstanding list (spec §13). Derived entirely from open
 * Sales Invoices; never a second source of truth (docs/RECEIVABLE_PAYABLE_MODULE.md).
 */
export default function ReceivablesPage() {
  const navigate = useNavigate();
  const [asOfDate, setAsOfDate] = useState(todayIso());
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const debouncedSearch = useDebouncedValue(search, 300);

  const handleAsOfDateChange = (next: string) => {
    setAsOfDate(next || todayIso());
    setPage(1);
  };

  const summaryQuery = useQuery({
    queryKey: ["receivables", "summary", asOfDate],
    queryFn: () => getReceivableSummary({ as_of_date: asOfDate }),
  });

  const customersQuery = useQuery({
    queryKey: ["receivables", "customers", asOfDate, debouncedSearch, page],
    queryFn: () =>
      listReceivableCustomers({
        as_of_date: asOfDate,
        search: debouncedSearch || undefined,
        page,
        page_size: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Receivables"
        description="How much customers currently owe, and how overdue it is."
      />

      {summaryQuery.data && (
        <AgingSummaryCards
          totalLabel="Total Receivable"
          total={summaryQuery.data.total_receivable}
          notDue={summaryQuery.data.not_due}
          dueToday={summaryQuery.data.due_today}
          overdue={summaryQuery.data.overdue}
          partiesWithOutstanding={{
            label: "Customers With Outstanding",
            count: summaryQuery.data.customers_with_outstanding,
          }}
        />
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
        <Input
          placeholder="Search customer, invoice #..."
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          className="sm:max-w-xs"
        />
        <div className="flex items-center gap-2">
          <span className="text-muted-foreground text-sm">As Of</span>
          <DatePicker value={asOfDate} onChange={handleAsOfDateChange} className="sm:w-40" />
        </div>
      </div>

      {customersQuery.isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, index) => (
            <Skeleton key={index} className="h-12 w-full" />
          ))}
        </div>
      ) : customersQuery.isError ? (
        <ErrorState
          message={toApiError(customersQuery.error).message}
          onRetry={() => void customersQuery.refetch()}
        />
      ) : customersQuery.data && customersQuery.data.results.length === 0 ? (
        <EmptyState title="No outstanding customer invoices found." />
      ) : (
        <div className={customersQuery.isFetching ? "opacity-60 transition-opacity" : undefined}>
          <div className="overflow-hidden rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Customer</TableHead>
                  <TableHead>Total Outstanding</TableHead>
                  <TableHead>Not Due</TableHead>
                  <TableHead>Due Today</TableHead>
                  <TableHead>Overdue</TableHead>
                  <TableHead>Oldest Due Date</TableHead>
                  <TableHead>Last Payment Date</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {customersQuery.data?.results.map((row) => (
                  <TableRow
                    key={row.party_id}
                    className="cursor-pointer"
                    onClick={() => navigate(`/receivables/${row.party_id}`)}
                  >
                    <TableCell className="font-medium">{row.customer_name}</TableCell>
                    <TableCell className="font-medium">{formatCurrency(row.total_outstanding)}</TableCell>
                    <TableCell>{formatCurrency(row.not_due)}</TableCell>
                    <TableCell>{formatCurrency(row.due_today)}</TableCell>
                    <TableCell className="text-destructive">{formatCurrency(row.overdue)}</TableCell>
                    <TableCell>{formatDateOnly(row.oldest_due_date)}</TableCell>
                    <TableCell>{formatDateOnly(row.last_payment_date)}</TableCell>
                    <TableCell className="text-right" onClick={(e) => e.stopPropagation()}>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`View receivables for ${row.customer_name}`}
                        onClick={() => navigate(`/receivables/${row.party_id}`)}
                      >
                        <Eye className="size-4" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          {customersQuery.data && (
            <div className="mt-4">
              <Pagination
                page={page}
                pageSize={PAGE_SIZE}
                count={customersQuery.data.count}
                onPageChange={setPage}
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
