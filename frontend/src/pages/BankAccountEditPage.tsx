import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageHeader } from "@/components/common/PageHeader";
import { BankAccountForm } from "@/features/banking/BankAccountForm";
import {
  toBankAccountUpdatePayload,
  type BankAccountFormValues,
} from "@/features/banking/bank-account-schema";
import { toApiError } from "@/services/apiClient";
import { getBankAccount, updateBankAccount } from "@/services/bankAccountService";
import type { BankAccount } from "@/types/bankAccount";

function accountToFormValues(account: BankAccount): BankAccountFormValues {
  return {
    account_name: account.account_name,
    account_type: account.account_type,
    bank_name: account.bank_name,
    // The raw account number is never sent back by the API (spec §45) — the
    // edit form never displays or resubmits it (see BankAccountForm's
    // disabled Account Number field), so this is only ever a display
    // placeholder, never a real value that could be silently corrupted.
    account_number: account.account_number_masked,
    ifsc_code: account.ifsc_code,
    branch_name: account.branch_name,
    opening_balance: Number(account.opening_balance),
    opening_balance_date: account.opening_balance_date ?? "",
    notes: account.notes,
    is_active: account.is_active,
  };
}

export default function BankAccountEditPage() {
  const { id } = useParams<{ id: string }>();
  const accountId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const {
    data: account,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["bank-accounts", "detail", accountId],
    queryFn: () => getBankAccount(accountId),
    enabled: Number.isFinite(accountId),
  });

  const updateMutation = useMutation({
    mutationFn: (values: BankAccountFormValues) =>
      updateBankAccount(
        accountId,
        toBankAccountUpdatePayload(values, {
          includeOpeningBalance: !account?.has_effective_transactions,
        }),
      ),
    onSuccess: (updated) => {
      toast.success("Account updated successfully.");
      void queryClient.invalidateQueries({ queryKey: ["bank-accounts"] });
      navigate(`/banking/accounts/${updated.id}`);
    },
  });

  if (!Number.isFinite(accountId)) {
    return <Navigate to="/banking/accounts" replace />;
  }

  if (isLoading) {
    return <LoadingState label="Loading account..." />;
  }

  if (isError || !account) {
    return <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />;
  }

  const handleSubmit = async (values: BankAccountFormValues) => {
    await updateMutation.mutateAsync(values);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader
        title="Edit Account"
        description={`Update details for ${account.account_name}.`}
      />
      <BankAccountForm
        defaultValues={accountToFormValues(account)}
        onSubmit={handleSubmit}
        submitLabel="Save Account"
        isEditing
        openingBalanceLocked={account.has_effective_transactions}
      />
    </div>
  );
}
