import { type ReactNode, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { DocumentRowActions } from "@/features/reports/DocumentRowActions";
import { ReportExportButtons } from "@/features/reports/ReportExportButtons";
import { ReportFilters } from "@/features/reports/ReportFilters";
import { ReportSummaryCards } from "@/features/reports/ReportSummaryCards";
import { ReportTable } from "@/features/reports/ReportTable";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { todayIso } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { getReport, listReports } from "@/services/reportService";
import type { ReportDefinition, ReportQueryParams, ReportRow } from "@/types/report";

const PAGE_SIZE = 25;

/** Per-report row actions; reports without an entry are view-only tables. */
const ROW_ACTIONS: Record<string, (row: ReportRow) => ReactNode> = {
  sales: (row) => <DocumentRowActions row={row} kind="invoice" />,
  purchases: (row) => <DocumentRowActions row={row} kind="bill" />,
};

/** The Day Book opens on today; every other report opens unfiltered. */
function defaultFilters(slug: string): Record<string, string> {
  return slug === "day-book" ? { from_date: todayIso(), to_date: todayIso() } : {};
}

/** One page for every report, rendered from its backend definition. */
export default function ReportPage() {
  const { slug = "" } = useParams<{ slug: string }>();
  const catalog = useQuery({
    queryKey: ["reports", "catalog"],
    queryFn: listReports,
    staleTime: Infinity,
  });

  if (catalog.isLoading) {
    return <Skeleton className="h-64 w-full" />;
  }
  if (catalog.isError) {
    return (
      <ErrorState
        message={toApiError(catalog.error).message}
        onRetry={() => void catalog.refetch()}
      />
    );
  }
  const definition = catalog.data?.find((report) => report.slug === slug);
  if (!definition) {
    return (
      <EmptyState
        title="Report not found."
        action={
          <Link to="/reports" className="text-primary text-sm hover:underline">
            Back to all reports
          </Link>
        }
      />
    );
  }
  return <ReportView key={definition.slug} definition={definition} />;
}

/** Keyed by slug, so filters never carry over from one report to another. */
function ReportView({ definition }: { definition: ReportDefinition }) {
  const [searchParams] = useSearchParams();
  const declared = new Set(definition.filters.map((spec) => spec.name));

  // Filters start from the URL (so a report can be linked to pre-filtered),
  // then live in state. Search is debounced before it reaches the API.
  const [filters, setFilters] = useState<Record<string, string>>(() => {
    const fromUrl = Object.fromEntries(
      [...searchParams.entries()].filter(([name]) => declared.has(name) || name === "ordering"),
    );
    return Object.keys(fromUrl).length ? fromUrl : defaultFilters(definition.slug);
  });
  const [search, setSearch] = useState(searchParams.get("search") ?? "");
  const [page, setPage] = useState(1);
  const debouncedSearch = useDebouncedValue(search, 300);

  const params: ReportQueryParams = {};
  for (const [name, value] of Object.entries(filters)) {
    if (value && name !== "search") params[name] = value;
  }
  if (debouncedSearch.trim()) params.search = debouncedSearch.trim();

  const report = useQuery({
    queryKey: ["reports", definition.slug, params, page],
    queryFn: () => getReport(definition.slug, { ...params, page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  });

  const changeFilter = (name: string, value: string) => {
    setFilters((current) => ({ ...current, [name]: value }));
    setPage(1);
  };
  const changeSearch = (value: string) => {
    setSearch(value);
    setPage(1);
  };
  const reset = () => {
    setFilters(defaultFilters(definition.slug));
    setSearch("");
    setPage(1);
  };

  const data = report.data;
  const labels = Object.fromEntries((data?.applied_filters ?? []).map((f) => [f.name, f.value]));

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <Link
          to="/reports"
          className="text-muted-foreground hover:text-foreground inline-flex items-center gap-1 text-sm"
        >
          <ArrowLeft className="size-4" />
          Reports
        </Link>
        <PageHeader
          title={definition.title}
          description={definition.description}
          action={<ReportExportButtons slug={definition.slug} params={params} disabled={!data} />}
        />
      </div>

      <ReportFilters
        definition={definition}
        values={filters}
        labels={labels}
        search={search}
        onSearchChange={changeSearch}
        onChange={changeFilter}
        onReset={reset}
      />

      {report.isLoading ? (
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {Array.from({ length: 4 }).map((_, index) => (
              <Skeleton key={index} className="h-20" />
            ))}
          </div>
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-10 w-full" />
          ))}
        </div>
      ) : report.isError ? (
        <ErrorState
          message={toApiError(report.error).message}
          onRetry={() => void report.refetch()}
        />
      ) : data ? (
        <div
          className={report.isFetching ? "space-y-6 opacity-60 transition-opacity" : "space-y-6"}
        >
          <ReportSummaryCards fields={definition.summary_fields} summary={data.summary} />

          {data.sections
            .filter((section) => section.rows.length > 0)
            .map((section) => (
              <Card key={section.key}>
                <CardHeader>
                  <CardTitle>{section.title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <ReportTable
                    columns={section.columns}
                    rows={section.rows}
                    onFilter={changeFilter}
                  />
                </CardContent>
              </Card>
            ))}

          {data.results.length === 0 ? (
            <EmptyState title={definition.empty_message} />
          ) : (
            <div className="space-y-4">
              <ReportTable
                columns={definition.columns}
                rows={data.results}
                onFilter={changeFilter}
                renderActions={ROW_ACTIONS[definition.slug]}
              />
              <Pagination
                page={page}
                pageSize={PAGE_SIZE}
                count={data.count}
                onPageChange={setPage}
              />
              <p className="text-muted-foreground text-xs">
                Drafts and cancelled transactions are excluded. Summary figures cover all{" "}
                {data.count.toLocaleString("en-IN")} matching rows, not just this page.
              </p>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
