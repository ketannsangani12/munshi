import { useEffect, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, MoreHorizontal, Pencil, Plus, Power, PowerOff } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { Pagination } from "@/components/common/Pagination";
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
import type { PartyStatusFilter } from "@/features/parties/PartyFilters";
import { PartyStatusBadge } from "@/features/parties/PartyStatusBadge";
import { PartyTypeBadge } from "@/features/parties/PartyTypeBadge";
import { toApiError } from "@/services/apiClient";
import { listParties, updateParty } from "@/services/partyService";
import type { PartyListItem, PartyType } from "@/types/party";

const PAGE_SIZE = 25;

function formatCurrency(amount: string): string {
  const value = Number(amount);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(value);
}

interface PartyListTableProps {
  /** Which tab this table renders. A BOTH party matches either tab. */
  tab: Extract<PartyType, "CUSTOMER" | "SUPPLIER">;
  entityLabel: "customer" | "supplier";
  search: string;
  status: PartyStatusFilter;
  /** Reports the filtered result count up, e.g. for a badge on the tab trigger. */
  onCountChange?: (count: number) => void;
}

/** The paginated list of parties for one Parties-page tab (Customers or Suppliers). */
export function PartyListTable({
  tab,
  entityLabel,
  search,
  status,
  onCountChange,
}: PartyListTableProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [pendingToggle, setPendingToggle] = useState<PartyListItem | null>(null);

  const hasFilters = search !== "" || status !== "ALL";

  const queryParams = {
    search: search || undefined,
    // BOTH parties belong to both tabs — they're a customer and a supplier at once.
    party_type: `${tab},BOTH`,
    is_active: status === "ALL" ? undefined : status === "ACTIVE",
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

  useEffect(() => {
    if (data) onCountChange?.(data.count);
  }, [data, onCountChange]);

  if (isLoading) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 5 }).map((_, index) => (
          <Skeleton key={index} className="h-12 w-full" />
        ))}
      </div>
    );
  }

  if (isError) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  if (data && data.results.length === 0) {
    return hasFilters ? (
      <EmptyState
        title={`No ${entityLabel}s match your search.`}
        description="Try a different search term or clear the filters."
      />
    ) : (
      <EmptyState
        title={`No ${entityLabel}s found.`}
        description={`Add your first ${entityLabel} to get started.`}
        action={
          <Button asChild>
            <Link to="/parties/new">
              <Plus className="size-4" />
              Add Party
            </Link>
          </Button>
        }
      />
    );
  }

  return (
    <>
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
    </>
  );
}
