import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  Check,
  ClipboardList,
  Eye,
  MoreHorizontal,
  Pencil,
  Plus,
  Truck,
  Users,
} from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useAuth } from "@/features/auth/useAuth";
import { JobWorkCompletionDialog } from "@/features/job-work/JobWorkCompletionDialog";
import { JobWorkDeliveryDialog } from "@/features/job-work/JobWorkDeliveryDialog";
import { JobWorkAssignmentDialog } from "@/features/job-work/JobWorkAssignmentDialog";
import { JobWorkEntryFilters } from "@/features/job-work/JobWorkEntryFilters";
import { JobWorkEntryStatusBadge } from "@/features/job-work/JobWorkEntryStatus";
import {
  canEditEntryNotes,
  canManageJobWorkProduction,
  hasAssignableQuantity,
} from "@/features/job-work/assignment-rules";
import { entriesRoute, isEntryId } from "@/features/job-work/useJobWorkEntry";
import { formatReportValue } from "@/features/reports/report-format";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { formatDate } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { entryKeys, listJobWorkEntries } from "@/services/jobWorkEntryService";
import {
  JOB_WORK_STATUS_LABELS,
  type JobWorkEntry,
  type JobWorkEntryStatus,
} from "@/types/jobWorkEntry";

const PAGE_SIZE = 25;

function numericParam(params: URLSearchParams, key: string) {
  const value = Number(params.get(key));
  return isEntryId(value) ? value : undefined;
}

export default function JobWorkEntriesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { user } = useAuth();
  const [assigning, setAssigning] = useState<JobWorkEntry | null>(null);
  const [completing, setCompleting] = useState<JobWorkEntry | null>(null);
  const [delivering, setDelivering] = useState<JobWorkEntry | null>(null);
  const canManageProduction = canManageJobWorkProduction(user?.role);
  const status = searchParams.get("status");
  const deliveryStatus = searchParams.get("delivery_status");
  const challan = searchParams.get("challan_number")?.trim();
  const filters = {
    search: searchParams.get("search") ?? "",
    party: numericParam(searchParams, "party"),
    status:
      status && Object.prototype.hasOwnProperty.call(JOB_WORK_STATUS_LABELS, status)
        ? (status as JobWorkEntryStatus)
        : undefined,
    machine: numericParam(searchParams, "machine"),
    karigar: numericParam(searchParams, "karigar"),
    delivery_status:
      deliveryStatus &&
      ["PENDING", "READY_TO_DELIVER", "PARTIALLY_DELIVERED", "DELIVERED"].includes(deliveryStatus)
        ? (deliveryStatus as JobWorkEntry["delivery_status"])
        : undefined,
  };
  const page = numericParam(searchParams, "page") ?? 1;
  const queryText = useDebouncedValue(filters.search.trim(), 300);
  const params = {
    ...filters,
    search: queryText || undefined,
    challan_number: challan || undefined,
    page,
    page_size: PAGE_SIZE,
  };
  const entries = useQuery({
    queryKey: entryKeys.list(params),
    queryFn: () => listJobWorkEntries(params),
    placeholderData: keepPreviousData,
  });
  const hasFilters = Boolean(challan) || Object.values(filters).some(Boolean);
  const addEntry = (
    <Button asChild>
      <Link to={`${entriesRoute}/new`}>
        <Plus className="size-4" />
        Add Job Work Entry
      </Link>
    </Button>
  );

  const setFilter = (field: string, value: string | number | null) => {
    const next = new URLSearchParams(searchParams);
    if (value === null || value === "") next.delete(field);
    else next.set(field, String(value));
    next.delete("page");
    setSearchParams(next, { replace: true });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Job Work Entries"
        description={
          challan
            ? `Entries for challan ${challan}.`
            : "Track party kapad received against physical challans."
        }
        action={addEntry}
      />
      <JobWorkEntryFilters
        filters={filters}
        onChange={setFilter}
        onClear={hasFilters ? () => setSearchParams({}, { replace: true }) : undefined}
      />

      {entries.isPending ? (
        <LoadingState label="Loading job work entries…" />
      ) : entries.isError ? (
        <ErrorState
          message={toApiError(entries.error).message}
          onRetry={() => void entries.refetch()}
        />
      ) : entries.data.results.length === 0 ? (
        <EmptyState
          title={hasFilters ? "No entries match your filters." : "No job work entries found."}
          description={
            hasFilters
              ? "Try a different search or clear the filters."
              : "Add your first entry to track kapad received from a party."
          }
          action={hasFilters ? undefined : addEntry}
        />
      ) : (
        <div className="space-y-4" aria-busy={entries.isFetching}>
          <div className="min-w-0 overflow-hidden rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Received Date</TableHead>
                  <TableHead>Party Name</TableHead>
                  <TableHead>Challan Number</TableHead>
                  <TableHead>Design Number</TableHead>
                  <TableHead className="text-right">Received Quantity</TableHead>
                  <TableHead>Delivery</TableHead>
                  <TableHead>Machine</TableHead>
                  <TableHead>Karigar</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {entries.data.results.map((entry) => {
                  const detail = `${entriesRoute}/${entry.id}`;
                  const machines =
                    entry.assigned_machines.map((machine) => machine.machine_number).join(", ") ||
                    "Not Assigned";
                  const karigars =
                    entry.assigned_karigars.map((karigar) => karigar.name).join(", ") ||
                    "Not Assigned";
                  return (
                    <TableRow key={entry.id}>
                      <TableCell>{formatDate(entry.received_date)}</TableCell>
                      <TableCell className="max-w-48 truncate" title={entry.party_name}>
                        {entry.party_name}
                      </TableCell>
                      <TableCell className="max-w-44" title={entry.challan_number}>
                        <Link
                          to={detail}
                          className="focus-visible:ring-ring group inline-flex max-w-full rounded-full focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:outline-none"
                        >
                          <Badge
                            variant="outline"
                            className="border-primary/20 bg-primary/10 text-primary group-hover:bg-primary/20 max-w-full font-semibold tabular-nums"
                          >
                            <span className="truncate">{entry.challan_number}</span>
                          </Badge>
                        </Link>
                      </TableCell>
                      <TableCell className="max-w-44" title={entry.design_number}>
                        <Badge
                          variant="secondary"
                          className="max-w-full font-semibold tabular-nums"
                        >
                          <span className="truncate">{entry.design_number}</span>
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {formatReportValue("quantity", entry.received_quantity)} {entry.unit_name}
                      </TableCell>
                      <TableCell className="min-w-40">
                        <Badge
                          variant={
                            entry.delivery_status === "DELIVERED"
                              ? "success"
                              : entry.delivery_status === "PARTIALLY_DELIVERED"
                                ? "warning"
                                : entry.delivery_status === "READY_TO_DELIVER"
                                  ? "secondary"
                                  : "outline"
                          }
                        >
                          {entry.delivery_status.replace(/_/g, " ")}
                        </Badge>
                        <p className="text-muted-foreground mt-1 text-xs tabular-nums">
                          {formatReportValue("quantity", entry.available_ready_quantity)} ready ·{" "}
                          {formatReportValue("quantity", entry.delivered_quantity)} delivered
                        </p>
                      </TableCell>
                      <TableCell className="max-w-36 truncate" title={machines}>
                        {machines}
                      </TableCell>
                      <TableCell className="max-w-36 truncate" title={karigars}>
                        {karigars}
                      </TableCell>
                      <TableCell>
                        <JobWorkEntryStatusBadge status={entry.status} />
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center justify-end gap-2">
                          {canManageProduction && Number(entry.in_production_quantity) > 0 && (
                            <Button
                              size="sm"
                              variant="outline"
                              aria-haspopup="dialog"
                              onClick={() => setCompleting(entry)}
                            >
                              <Check />
                              Complete Job Work
                            </Button>
                          )}
                          <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Actions for entry ${entry.id}`}
                              >
                                <MoreHorizontal />
                              </Button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end">
                              <DropdownMenuItem asChild>
                                <Link to={detail}>
                                  <Eye />
                                  View
                                </Link>
                              </DropdownMenuItem>
                              {(entry.status === "RECEIVED" || canEditEntryNotes(entry)) && (
                                <DropdownMenuItem asChild>
                                  <Link to={`${detail}/edit`}>
                                    <Pencil />
                                    {entry.active_assignment_count > 0 ? "Edit Notes" : "Edit"}
                                  </Link>
                                </DropdownMenuItem>
                              )}
                              {canManageProduction && hasAssignableQuantity(entry) && (
                                <DropdownMenuItem onSelect={() => setAssigning(entry)}>
                                  <Users />
                                  Assign Machine &amp; Karigar
                                </DropdownMenuItem>
                              )}
                              {canManageProduction &&
                                Number(entry.available_ready_quantity) > 0 && (
                                  <DropdownMenuItem onSelect={() => setDelivering(entry)}>
                                    <Truck />
                                    Record Delivery
                                  </DropdownMenuItem>
                                )}
                              {entry.has_assignments && (
                                <DropdownMenuItem asChild>
                                  <Link to={`${detail}#assignments`}>
                                    <ClipboardList />
                                    Manage Assignments
                                  </Link>
                                </DropdownMenuItem>
                              )}
                            </DropdownMenuContent>
                          </DropdownMenu>
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            count={entries.data.count}
            onPageChange={(nextPage) => {
              if (entries.isPlaceholderData) return;
              const next = new URLSearchParams(searchParams);
              if (nextPage === 1) next.delete("page");
              else next.set("page", String(nextPage));
              setSearchParams(next);
            }}
          />
        </div>
      )}
      {assigning && (
        <JobWorkAssignmentDialog entry={assigning} onClose={() => setAssigning(null)} />
      )}
      {completing && (
        <JobWorkCompletionDialog entry={completing} onClose={() => setCompleting(null)} />
      )}
      <JobWorkDeliveryDialog
        entry={delivering}
        open={Boolean(delivering)}
        onOpenChange={(open) => {
          if (!open) setDelivering(null);
        }}
      />
    </div>
  );
}
