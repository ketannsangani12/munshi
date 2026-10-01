import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  BankAccount,
  BankAccountListItem,
  BankAccountListParams,
  BankAccountPayload,
  BankAccountSummary,
  BankAccountTransaction,
  BankAccountTransactionParams,
  BankLedgerParams,
  BankLedgerResponse,
} from "@/types/bankAccount";

/** GET /api/banking/accounts/ — unpaginated, a company's accounts are a small reference list. */
export async function listBankAccounts(
  params: BankAccountListParams = {},
): Promise<BankAccountListItem[]> {
  const { data } = await apiClient.get<BankAccountListItem[]>("/banking/accounts/", { params });
  return data;
}

/** GET /api/banking/accounts/{id}/ */
export async function getBankAccount(id: number): Promise<BankAccount> {
  const { data } = await apiClient.get<BankAccount>(`/banking/accounts/${id}/`);
  return data;
}

/** POST /api/banking/accounts/ */
export async function createBankAccount(payload: BankAccountPayload): Promise<BankAccount> {
  const { data } = await apiClient.post<BankAccount>("/banking/accounts/", payload);
  return data;
}

/** PATCH /api/banking/accounts/{id}/ (partial update — used for edit and for activate/deactivate) */
export async function updateBankAccount(
  id: number,
  payload: Partial<BankAccountPayload>,
): Promise<BankAccount> {
  const { data } = await apiClient.patch<BankAccount>(`/banking/accounts/${id}/`, payload);
  return data;
}

/** DELETE /api/banking/accounts/{id}/ — rejected by the backend if the account has transactions. */
export async function deleteBankAccount(id: number): Promise<void> {
  await apiClient.delete(`/banking/accounts/${id}/`);
}

/** GET /api/banking/accounts/{id}/summary/ */
export async function getBankAccountSummary(
  id: number,
  params: { from_date?: string; to_date?: string } = {},
): Promise<BankAccountSummary> {
  const { data } = await apiClient.get<BankAccountSummary>(`/banking/accounts/${id}/summary/`, {
    params,
  });
  return data;
}

/** GET /api/banking/accounts/{id}/transactions/ — paginated, read-only preview (not the full Bank Ledger). */
export async function getBankAccountTransactions(
  id: number,
  params: BankAccountTransactionParams = {},
): Promise<PaginatedResponse<BankAccountTransaction>> {
  const { data } = await apiClient.get<PaginatedResponse<BankAccountTransaction>>(
    `/banking/accounts/${id}/transactions/`,
    { params },
  );
  return data;
}

/** GET /api/banking/ledger/ — the Bank Ledger statement for one account. */
export async function getBankLedger(params: BankLedgerParams): Promise<BankLedgerResponse> {
  const { data } = await apiClient.get<BankLedgerResponse>("/banking/ledger/", { params });
  return data;
}

/**
 * GET /api/banking/ledger/pdf/ — fetched as a blob (so the Authorization
 * header is attached) and saved, with every filtered row, not just one page.
 */
export async function downloadBankLedgerPdf(
  params: Omit<BankLedgerParams, "page" | "page_size">,
  fileName: string,
): Promise<void> {
  const response = await apiClient.get("/banking/ledger/pdf/", { params, responseType: "blob" });
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
