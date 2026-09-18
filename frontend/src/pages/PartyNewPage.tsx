import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/PageHeader";
import { PartyForm } from "@/features/parties/PartyForm";
import { toPartyPayload, type PartyFormValues } from "@/features/parties/party-schema";
import { createParty } from "@/services/partyService";

export default function PartyNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const createMutation = useMutation({
    mutationFn: createParty,
    onSuccess: (party) => {
      toast.success("Party created successfully.");
      void queryClient.invalidateQueries({ queryKey: ["parties"] });
      navigate(`/parties/${party.id}`);
    },
  });

  const handleSubmit = async (values: PartyFormValues) => {
    await createMutation.mutateAsync(toPartyPayload(values));
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title="Add Party" description="Create a new customer or supplier." />
      <PartyForm onSubmit={handleSubmit} submitLabel="Save Party" />
    </div>
  );
}
