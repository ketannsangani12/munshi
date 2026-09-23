import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CreditCard, Pencil, Power, PowerOff, Trash2, Wallet } from "lucide-react";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PartyStatusBadge } from "@/features/parties/PartyStatusBadge";
import { PartyTypeBadge } from "@/features/parties/PartyTypeBadge";
import { toApiError } from "@/services/apiClient";
import { deleteParty, getParty, getPartyLedger, updateParty } from "@/services/partyService";
import { OPENING_BALANCE_TYPE_LABELS } from "@/types/party";

function formatCurrency(amount: string | number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function formatDate(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(iso),
  );
}

interface InfoFieldProps {
  label: string;
  value?: string;
  className?: string;
}

function InfoField({ label, value, className }: InfoFieldProps) {
  return (
    <div className={className}>
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className="text-foreground text-sm">{value || "—"}</p>
    </div>
  );
}

function SummaryCard({
  title,
  value,
  icon: Icon,
}: {
  title: string;
  value: string;
  icon: typeof Wallet;
}) {
  return (
    <Card>
      <CardContent className="flex items-center justify-between p-4">
        <div>
          <p className="text-muted-foreground text-xs">{title}</p>
          <p className="text-foreground mt-1 text-xl font-semibold">{value}</p>
        </div>
        <div className="bg-muted flex size-9 items-center justify-center rounded-full">
          <Icon className="text-muted-foreground size-4" />
        </div>
      </CardContent>
    </Card>
  );
}

const EMPTY_TAB_MESSAGES = {
  transactions: "No transactions yet.",
  invoices: "No invoices yet.",
  payments: "No payments yet.",
} as const;

export default function PartyDetailPage() {
  const { id } = useParams<{ id: string }>();
  const partyId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [confirmAction, setConfirmAction] = useState<"toggle" | "delete" | null>(null);

  const {
    data: party,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["parties", "detail", partyId],
    queryFn: () => getParty(partyId),
    enabled: Number.isFinite(partyId),
  });

  const ledgerQuery = useQuery({
    queryKey: ["parties", "ledger", partyId],
    queryFn: () => getPartyLedger(partyId),
    enabled: Number.isFinite(partyId),
  });

  const toggleActiveMutation = useMutation({
    mutationFn: () => updateParty(partyId, { is_active: !party?.is_active }),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active ? "Party activated successfully." : "Party deactivated successfully.",
      );
      void queryClient.invalidateQueries({ queryKey: ["parties"] });
      setConfirmAction(null);
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteParty(partyId),
    onSuccess: () => {
      toast.success("Party deleted successfully.");
      void queryClient.invalidateQueries({ queryKey: ["parties"] });
      navigate("/parties");
    },
    onError: (mutationError) => {
      toast.error(toApiError(mutationError).message);
      setConfirmAction(null);
    },
  });

  if (!Number.isFinite(partyId)) {
    return <Navigate to="/parties" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading party..." />;
  }

  if (isError || !party) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const totalReceivable = party.opening_balance_type === "RECEIVABLE" ? party.opening_balance : "0";
  const totalPayable = party.opening_balance_type === "PAYABLE" ? party.opening_balance : "0";

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <h1 className="text-foreground text-2xl font-semibold tracking-tight">{party.name}</h1>
          <div className="flex items-center gap-2">
            <PartyTypeBadge partyType={party.party_type} />
            <PartyStatusBadge isActive={party.is_active} />
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Button variant="outline" onClick={() => navigate(`/parties/${party.id}/edit`)}>
            <Pencil className="size-4" />
            Edit
          </Button>
          <Button variant="outline" onClick={() => setConfirmAction("toggle")}>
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
          </Button>
          <Button variant="destructive" onClick={() => setConfirmAction("delete")}>
            <Trash2 className="size-4" />
            Delete
          </Button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <SummaryCard
          title="Total Receivable"
          value={formatCurrency(totalReceivable)}
          icon={Wallet}
        />
        <SummaryCard title="Total Payable" value={formatCurrency(totalPayable)} icon={CreditCard} />
        <SummaryCard
          title="Opening Balance"
          value={`${formatCurrency(party.opening_balance)} (${OPENING_BALANCE_TYPE_LABELS[party.opening_balance_type]})`}
          icon={Wallet}
        />
      </div>

      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="transactions">Transactions</TabsTrigger>
          <TabsTrigger value="invoices">Invoices</TabsTrigger>
          <TabsTrigger value="payments">Payments</TabsTrigger>
          <TabsTrigger value="ledger">Ledger</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Basic Information</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <InfoField label="Party Name" value={party.name} />
              <InfoField label="Contact Person" value={party.contact_person} />
              <InfoField label="Phone" value={party.phone} />
              <InfoField label="Alternate Phone" value={party.alternate_phone} />
              <InfoField label="Email" value={party.email} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Tax Information</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <InfoField label="GSTIN" value={party.gstin} />
              <InfoField label="PAN" value={party.pan} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Billing Address</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <InfoField label="Address" value={party.billing_address} className="sm:col-span-2" />
              <InfoField label="City" value={party.billing_city} />
              <InfoField label="State" value={party.billing_state} />
              <InfoField label="Pincode" value={party.billing_pincode} />
              <InfoField label="Country" value={party.billing_country} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Shipping Address</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <InfoField label="Address" value={party.shipping_address} className="sm:col-span-2" />
              <InfoField label="City" value={party.shipping_city} />
              <InfoField label="State" value={party.shipping_state} />
              <InfoField label="Pincode" value={party.shipping_pincode} />
              <InfoField label="Country" value={party.shipping_country} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Financial Information</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <InfoField label="Opening Balance" value={formatCurrency(party.opening_balance)} />
              <InfoField
                label="Balance Type"
                value={OPENING_BALANCE_TYPE_LABELS[party.opening_balance_type]}
              />
              <InfoField label="Credit Limit" value={formatCurrency(party.credit_limit)} />
              <InfoField
                label="Payment Terms"
                value={
                  party.payment_term_name === null
                    ? undefined
                    : party.uses_company_default
                      ? `Company Default (${party.payment_term_name})`
                      : party.payment_term_name
                }
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Notes</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-foreground text-sm whitespace-pre-wrap">{party.notes || "—"}</p>
              <Separator className="my-4" />
              <div className="grid gap-4 sm:grid-cols-2">
                <InfoField label="Created" value={formatDate(party.created_at)} />
                <InfoField label="Last Updated" value={formatDate(party.updated_at)} />
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="transactions">
          <EmptyState title={EMPTY_TAB_MESSAGES.transactions} />
        </TabsContent>

        <TabsContent value="invoices">
          <EmptyState title={EMPTY_TAB_MESSAGES.invoices} />
        </TabsContent>

        <TabsContent value="payments">
          <EmptyState title={EMPTY_TAB_MESSAGES.payments} />
        </TabsContent>

        <TabsContent value="ledger">
          {ledgerQuery.isLoading ? (
            <LoadingState label="Loading ledger..." />
          ) : ledgerQuery.data && ledgerQuery.data.entries.length === 0 ? (
            <EmptyState
              title="No transactions yet."
              description="Sales invoices, purchase bills and payments will appear here once those modules are built."
            />
          ) : (
            <EmptyState title="No transactions yet." />
          )}
        </TabsContent>
      </Tabs>

      <ConfirmDialog
        open={confirmAction === "toggle"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title={party.is_active ? "Deactivate party" : "Activate party"}
        description={
          party.is_active
            ? `Are you sure you want to deactivate ${party.name}? It will no longer appear in party selection lists.`
            : `Are you sure you want to activate ${party.name}?`
        }
        confirmLabel={party.is_active ? "Deactivate" : "Activate"}
        variant={party.is_active ? "destructive" : "default"}
        isLoading={toggleActiveMutation.isPending}
        onConfirm={() => toggleActiveMutation.mutate()}
      />

      <ConfirmDialog
        open={confirmAction === "delete"}
        onOpenChange={(open) => !open && setConfirmAction(null)}
        title="Delete party"
        description={`Are you sure you want to permanently delete ${party.name}? This cannot be undone.`}
        confirmLabel="Delete"
        variant="destructive"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}
