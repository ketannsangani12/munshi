import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  Expense,
  ExpenseListItem,
  ExpenseListParams,
  ExpensePayload,
} from "@/types/expense";

/** GET /api/expenses/ */
export async function listExpenses(
  params: ExpenseListParams = {},
): Promise<PaginatedResponse<ExpenseListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<ExpenseListItem>>("/expenses/", {
    params,
  });
  return data;
}

/** GET /api/expenses/{id}/ */
export async function getExpense(id: number): Promise<Expense> {
  const { data } = await apiClient.get<Expense>(`/expenses/${id}/`);
  return data;
}

/** POST /api/expenses/ — always created as DRAFT. */
export async function createExpense(payload: ExpensePayload): Promise<Expense> {
  const { data } = await apiClient.post<Expense>("/expenses/", payload);
  return data;
}

/** PUT /api/expenses/{id}/ — DRAFT expenses only. */
export async function updateExpense(id: number, payload: ExpensePayload): Promise<Expense> {
  const { data } = await apiClient.put<Expense>(`/expenses/${id}/`, payload);
  return data;
}

/** DELETE /api/expenses/{id}/ — DRAFT expenses only. */
export async function deleteExpense(id: number): Promise<void> {
  await apiClient.delete(`/expenses/${id}/`);
}

/** POST /api/expenses/{id}/record/ — DRAFT becomes RECORDED. */
export async function recordExpense(id: number): Promise<Expense> {
  const { data } = await apiClient.post<Expense>(`/expenses/${id}/record/`);
  return data;
}

/** POST /api/expenses/{id}/cancel/ — RECORDED becomes CANCELLED. */
export async function cancelExpense(id: number): Promise<Expense> {
  const { data } = await apiClient.post<Expense>(`/expenses/${id}/cancel/`);
  return data;
}

/** POST /api/expenses/{id}/duplicate/ -> a new, independent DRAFT. */
export async function duplicateExpense(id: number): Promise<Expense> {
  const { data } = await apiClient.post<Expense>(`/expenses/${id}/duplicate/`);
  return data;
}

/**
 * GET /api/expenses/{id}/pdf/ — fetches the PDF as a blob (so the
 * Authorization header can be attached) and triggers a browser download.
 */
export async function downloadExpensePdf(id: number, expenseNumber: string): Promise<void> {
  const response = await apiClient.get(`/expenses/${id}/pdf/`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${expenseNumber}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
