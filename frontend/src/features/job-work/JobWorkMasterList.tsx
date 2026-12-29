import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryKey,
} from "@tanstack/react-query";
import { Eye, MoreHorizontal, Pencil, Plus, Power, PowerOff, Search, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { JobWorkStatusBadge, JobWorkStatusDialog } from "./JobWorkStatus";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { toApiError } from "@/services/apiClient";
import type { PaginatedResponse } from "@/types/api";
import type { JobWorkListParams, MachineProductionStatus } from "@/types/jobWork";

type StatusFilter = "all" | "active" | "inactive";
const productionFilters = [
  { value: "all", label: "All machines" },
  { value: "RUNNING", label: "Running" },
  { value: "IDLE", label: "Idle" },
] as const;
const PAGE_SIZE = 25;
export interface JobWorkListConfig<RecordType> {
  entity: "machine" | "karigar";
  title: string;
  description: string;
  route: string;
  searchLabel: string;
  emptyDescription: string;
  primary: { label: string; value: (record: RecordType) => string };
  secondary: { label: string; value: (record: RecordType) => string };
  productionColumns?: { label: string; render: (record: RecordType) => ReactNode }[];
  renderCard?: (record: RecordType, actions: ReactNode) => ReactNode;
  keys: {
    all: QueryKey;
    list: (params: JobWorkListParams) => QueryKey;
    detail: (id: number) => QueryKey;
  };
  list: (params: JobWorkListParams) => Promise<PaginatedResponse<RecordType>>;
  updateStatus: (id: number, isActive: boolean) => Promise<RecordType>;
}

function AddRecordButton({ route, label }: { route: string; label: string }) {
  return (
    <Button asChild>
      <Link to={`${route}/new`}>
        <Plus className="size-4" />
        {label}
      </Link>
    </Button>
  );
}

function RecordActions({
  name,
  detailPath,
  isActive,
  onStatusChange,
  showView = true,
  allowDeactivate = true,
}: {
  name: string;
  detailPath: string;
  isActive: boolean;
  onStatusChange: () => void;
  showView?: boolean;
  allowDeactivate?: boolean;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={`Actions for ${name}`}>
          <MoreHorizontal className="size-4" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {showView && (
          <DropdownMenuItem asChild>
            <Link to={detailPath}>
              <Eye className="size-4" />
              View
            </Link>
          </DropdownMenuItem>
        )}
        <DropdownMenuItem asChild>
          <Link to={`${detailPath}/edit`}>
            <Pencil className="size-4" />
            Edit
          </Link>
        </DropdownMenuItem>
        {(!isActive || allowDeactivate) && (
          <DropdownMenuItem onSelect={onStatusChange}>
            {isActive ? <PowerOff /> : <Power />}
            {isActive ? "Deactivate" : "Activate"}
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function JobWorkMasterList<RecordType extends { id: number; is_active: boolean }>({
  config,
}: {
  config: JobWorkListConfig<RecordType>;
}) {
  const { entity, title, route, keys, productionColumns = [], renderCard } = config;
  const singular = entity === "machine" ? "Machine" : "Karigar";
  const plural = title.toLowerCase();
  const addButton = <AddRecordButton route={route} label={`Add ${singular}`} />;
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [productionStatus, setProductionStatus] = useState<MachineProductionStatus | "all">("all");
  const [page, setPage] = useState(1);
  const [pendingRecord, setPendingRecord] = useState<RecordType | null>(null);
  const debouncedSearch = useDebouncedValue(search.trim(), 300);
  const hasFilters = search !== "" || status !== "all" || productionStatus !== "all";

  const params: JobWorkListParams = {
    search: debouncedSearch || undefined,
    is_active: status === "all" ? undefined : status === "active",
    production_status: productionStatus === "all" ? undefined : productionStatus,
    page,
    page_size: PAGE_SIZE,
  };
  const records = useQuery({
    queryKey: keys.list(params),
    queryFn: () => config.list(params),
    placeholderData: keepPreviousData,
  });

  const statusMutation = useMutation({
    mutationFn: (record: RecordType) => config.updateStatus(record.id, !record.is_active),
    onSuccess: (record) => {
      queryClient.setQueryData(keys.detail(record.id), record);
      if (status !== "all" && records.data?.results.length === 1) {
        setPage((current) => Math.max(1, current - 1));
      }
      void queryClient.invalidateQueries({ queryKey: keys.all });
      toast.success(record.is_active ? `${singular} activated.` : `${singular} deactivated.`);
      setPendingRecord(null);
    },
    onError: (error) => toast.error(toApiError(error).message),
  });

  return (
    <div className="space-y-6">
      <PageHeader title={title} description={config.description} action={addButton} />

      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
        <div className="relative min-w-0 sm:w-72">
          <Search
            aria-hidden="true"
            className="text-muted-foreground pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2"
          />
          <Input
            type="search"
            aria-label={config.searchLabel}
            placeholder={entity === "machine" ? "Search machines…" : config.searchLabel}
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            className="bg-card pl-9"
          />
        </div>
        <Select
          value={status}
          onValueChange={(value: StatusFilter) => {
            setStatus(value);
            setPage(1);
          }}
        >
          <SelectTrigger aria-label="Filter by status" className="w-full sm:w-36">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            <SelectItem value="active">Active</SelectItem>
            <SelectItem value="inactive">Inactive</SelectItem>
          </SelectContent>
        </Select>
        {hasFilters && (
          <Button
            variant="ghost"
            onClick={() => {
              setSearch("");
              setStatus("all");
              setProductionStatus("all");
              setPage(1);
            }}
          >
            <X className="size-4" />
            Clear filters
          </Button>
        )}
      </div>

      {entity === "machine" && (
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <div
            role="group"
            aria-label="Filter by production status"
            className="bg-muted grid grid-cols-3 gap-0.5 rounded-lg p-1 max-sm:w-full"
          >
            {productionFilters.map(({ value, label }) => (
              <Button
                key={value}
                type="button"
                variant={productionStatus === value ? "outline" : "ghost"}
                size="sm"
                aria-pressed={productionStatus === value}
                className="px-2.5 sm:px-4"
                onClick={() => {
                  setProductionStatus(value);
                  setPage(1);
                }}
              >
                {label}
              </Button>
            ))}
          </div>
          {records.data && !records.isPlaceholderData && (
            <p className="text-muted-foreground text-sm">
              {records.data.count} {records.data.count === 1 ? "machine" : "machines"}
            </p>
          )}
        </div>
      )}

      {records.isPending ? (
        <LoadingState label={`Loading ${plural}…`} />
      ) : records.isError ? (
        <ErrorState
          message={toApiError(records.error).message}
          onRetry={() => void records.refetch()}
        />
      ) : records.data.results.length === 0 ? (
        <EmptyState
          title={hasFilters ? `No ${plural} match your filters.` : `No ${plural} found.`}
          description={
            hasFilters ? "Try a different search or clear the filters." : config.emptyDescription
          }
          action={hasFilters ? undefined : addButton}
        />
      ) : (
        <div className="space-y-4" aria-busy={records.isFetching}>
          {renderCard ? (
            <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,18rem),1fr))] gap-4">
              {records.data.results.map((record) => (
                <li key={record.id} className="min-w-0">
                  {renderCard(
                    record,
                    <RecordActions
                      name={config.primary.value(record)}
                      detailPath={`${route}/${record.id}`}
                      isActive={record.is_active}
                      onStatusChange={() => setPendingRecord(record)}
                      showView={entity !== "machine"}
                      allowDeactivate={entity !== "machine"}
                    />,
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <div className="min-w-0 overflow-hidden rounded-lg border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{config.primary.label}</TableHead>
                    <TableHead>{config.secondary.label}</TableHead>
                    <TableHead>Status</TableHead>
                    {productionColumns.map((column) => (
                      <TableHead key={column.label}>{column.label}</TableHead>
                    ))}
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {records.data.results.map((record) => {
                    const detailPath = `${route}/${record.id}`;
                    const name = config.primary.value(record);
                    const secondary = config.secondary.value(record);
                    return (
                      <TableRow key={record.id}>
                        <TableCell className="font-medium">
                          <Link to={detailPath} className="hover:underline">
                            {name}
                          </Link>
                        </TableCell>
                        <TableCell className="max-w-48 truncate" title={secondary}>
                          {secondary || "—"}
                        </TableCell>
                        <TableCell>
                          <JobWorkStatusBadge isActive={record.is_active} />
                        </TableCell>
                        {productionColumns.map((column) => (
                          <TableCell key={column.label}>{column.render(record)}</TableCell>
                        ))}
                        <TableCell className="text-right">
                          <RecordActions
                            name={name}
                            detailPath={detailPath}
                            isActive={record.is_active}
                            onStatusChange={() => setPendingRecord(record)}
                          />
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          )}
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            count={records.data.count}
            onPageChange={(nextPage) => {
              if (!records.isPlaceholderData) setPage(nextPage);
            }}
          />
        </div>
      )}

      <JobWorkStatusDialog
        entity={entity}
        recordName={pendingRecord ? `${singular} ${config.primary.value(pendingRecord)}` : ""}
        nextActive={pendingRecord ? !pendingRecord.is_active : null}
        isSaving={statusMutation.isPending}
        onCancel={() => setPendingRecord(null)}
        onConfirm={() => pendingRecord && statusMutation.mutate(pendingRecord)}
      />
    </div>
  );
}
