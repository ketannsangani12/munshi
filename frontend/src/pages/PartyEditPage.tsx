import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { PartyForm } from "@/features/parties/PartyForm";
import { toPartyPayload, type PartyFormValues } from "@/features/parties/party-schema";
import { toApiError } from "@/services/apiClient";
import { getParty, updateParty } from "@/services/partyService";
import type { Party } from "@/types/party";

function partyToFormValues(party: Party): PartyFormValues {
  return {
    name: party.name,
    party_type: party.party_type,
    contact_person: party.contact_person,
    phone: party.phone,
    alternate_phone: party.alternate_phone,
    email: party.email,
    billing: {
      address: party.billing_address,
      city: party.billing_city,
      state: party.billing_state,
      pincode: party.billing_pincode,
      country: party.billing_country,
    },
    shipping: {
      address: party.shipping_address,
      city: party.shipping_city,
      state: party.shipping_state,
      pincode: party.shipping_pincode,
      country: party.shipping_country,
    },
    gstin: party.gstin,
    pan: party.pan,
    opening_balance: Number(party.opening_balance),
    opening_balance_type: party.opening_balance_type,
    opening_balance_date: party.opening_balance_date,
    credit_limit: Number(party.credit_limit),
    payment_term: party.payment_term,
    notes: party.notes,
    is_active: party.is_active,
  };
}

export default function PartyEditPage() {
  const { id } = useParams<{ id: string }>();
  const partyId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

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

  const updateMutation = useMutation({
    mutationFn: (values: PartyFormValues) => updateParty(partyId, toPartyPayload(values)),
    onSuccess: (updated) => {
      toast.success("Party updated successfully.");
      void queryClient.invalidateQueries({ queryKey: ["parties"] });
      navigate(`/parties/${updated.id}`);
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

  const handleSubmit = async (values: PartyFormValues) => {
    await updateMutation.mutateAsync(values);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title="Edit Party" description={`Update details for ${party.name}.`} />
      <PartyForm
        defaultValues={partyToFormValues(party)}
        onSubmit={handleSubmit}
        submitLabel="Save Party"
      />
    </div>
  );
}
