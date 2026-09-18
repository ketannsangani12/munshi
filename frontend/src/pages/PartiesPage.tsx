import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, MoreHorizontal, Pencil, Plus, Power, PowerOff } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { Pagination } from "@/components/common/Pagination";
import { PageHeader } from "@/components/common/PageHeader";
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
  DEFAULT_PARTY_FILTERS,
  PartyFilters,
  type PartyFiltersValue,
} from "@/features/parties/PartyFilters";
import { PartyStatusBadge } from "@/features/parties/PartyStatusBadge";
import { PartyTypeBadge } from "@/features/parties/PartyTypeBadge";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { toApiError } from "@/services/apiClient";
import { listParties, updateParty } from "@/services/partyService";
import type { PartyListItem } from "@/types/party";

const PAGE_SIZE = 25;

function formatCurrency(amount: string): string {
  const value = Number(amount);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(value);
}

export default function PartiesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [filters, setFilters] = useState<PartyFiltersValue>(DEFAULT_PARTY_FILTERS);
  const [page, setPage] = useState(1);
  const [pendingToggle, setPendingToggle] = useState<PartyListItem | null>(null);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  // Reset to page 1 whenever a filter changes — done here, in the real event
  // handler, rather than in a useEffect watching the filter state (which
  // would call setState synchronously during render and cascade).
  const handleFiltersChange = (next: PartyFiltersValue) => {
    setFilters(next);
    setPage(1);
  };

  const queryParams = {
    search: debouncedSearch || undefined,
    party_type: filters.partyType === "ALL" ? undefined : filters.partyType,
    is_active: filters.status === "ALL" ? undefined : filters.status === "ACTIVE",
    page,
    page_size: PAGE_SIZE,
  };

  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["parties", "list", queryParams],
    queryFn: () => listParties(queryParams),
    placeholderData: keepPreviousData,
  });

  const toggleActiveMutation = useMutation({
    mutationFn: (party: PartyListItem) => updateParty(party.id, { is_active: !party.is_active }),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active ? "Party activated successfully." : "Party deactivated successfully.",
      );
      void queryClient.invalidateQueries({ queryKey: ["parties"] });
      setPendingToggle(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setPendingToggle(null);
    },
  });

  const hasFilters =
    filters.search !== "" || filters.partyType !== "ALL" || filters.status !== "ALL";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Parties"
        description="Manage customers and suppliers."
        action={
          <Button asChild>
            <Link to="/parties/new">
              <Plus className="size-4" />
              Add Party
            </Link>
          </Button>
        }
      />

      <PartyFilters value={filters} onChange={handleFiltersChange} />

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
            title="No parties match your search."
            description="Try a different search term or clear the filters."
          />
        ) : (
          <EmptyState
            title="No parties found."
            description="Add your first customer or supplier to get started."
            action={
              <Button asChild>
                <Link to="/parties/new">
                  <Plus className="size-4" />
                  Add Party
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
                  <TableHead>Party Name</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Contact</TableHead>
                  <TableHead>Phone</TableHead>
                  <TableHead>GSTIN</TableHead>
                  <TableHead className="whitespace-normal">Opening Balance</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="bg-background sticky right-0 border-l text-right">
                    Actions
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data?.results.map((party) => (
                  <TableRow
                    key={party.id}
                    className="cursor-pointer"
                    onClick={() => navigate(`/parties/${party.id}`)}
                  >
                    <TableCell className="max-w-48 truncate font-medium" title={party.name}>
                      {party.name}
                    </TableCell>
                    <TableCell>
                      <PartyTypeBadge partyType={party.party_type} />
                    </TableCell>
                    <TableCell className="max-w-36 truncate" title={party.contact_person}>
                      {party.contact_person || "—"}
                    </TableCell>
                    <TableCell>{party.phone || "—"}</TableCell>
                    <TableCell>{party.gstin || "—"}</TableCell>
                    <TableCell>{formatCurrency(party.opening_balance)}</TableCell>
                    <TableCell>
                      <PartyStatusBadge isActive={party.is_active} />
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
                            aria-label={`Actions for ${party.name}`}
                          >
                            <MoreHorizontal className="size-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onSelect={() => navigate(`/parties/${party.id}`)}>
                            <Eye className="size-4" />
                            View
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => navigate(`/parties/${party.id}/edit`)}>
                            <Pencil className="size-4" />
                            Edit
                          </DropdownMenuItem>
                          <DropdownMenuItem onSelect={() => setPendingToggle(party)}>
                            {party.is_active ? (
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
        open={pendingToggle !== null}
        onOpenChange={(open) => !open && setPendingToggle(null)}
        title={pendingToggle?.is_active ? "Deactivate party" : "Activate party"}
        description={
          pendingToggle?.is_active
            ? `Are you sure you want to deactivate ${pendingToggle?.name}? It will no longer appear in party selection lists.`
            : `Are you sure you want to activate ${pendingToggle?.name}?`
        }
        confirmLabel={pendingToggle?.is_active ? "Deactivate" : "Activate"}
        variant={pendingToggle?.is_active ? "destructive" : "default"}
        isLoading={toggleActiveMutation.isPending}
        onConfirm={() => pendingToggle && toggleActiveMutation.mutate(pendingToggle)}
      />
    </div>
  );
}
