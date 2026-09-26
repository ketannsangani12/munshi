import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { PageHeader } from "@/components/common/PageHeader";
import { BankAccountForm } from "@/features/banking/BankAccountForm";
import {
  toBankAccountPayload,
  type BankAccountFormValues,
} from "@/features/banking/bank-account-schema";
import { createBankAccount } from "@/services/bankAccountService";

export default function BankAccountNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const createMutation = useMutation({
    mutationFn: createBankAccount,
    onSuccess: (account) => {
      toast.success("Account created successfully.");
      void queryClient.invalidateQueries({ queryKey: ["bank-accounts"] });
      navigate(`/banking/accounts/${account.id}`);
    },
  });

  const handleSubmit = async (values: BankAccountFormValues) => {
    await createMutation.mutateAsync(toBankAccountPayload(values));
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title="Add Account" description="Create a new bank or cash account." />
      <BankAccountForm onSubmit={handleSubmit} submitLabel="Save Account" />
    </div>
  );
}
