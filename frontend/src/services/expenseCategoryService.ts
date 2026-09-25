import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type { ExpenseCategory, ExpenseCategoryPayload } from "@/types/expense";

/** GET /api/expense-categories/ */
export async function listExpenseCategories(
  params: { is_active?: boolean; page_size?: number } = {},
): Promise<PaginatedResponse<ExpenseCategory>> {
  const { data } = await apiClient.get<PaginatedResponse<ExpenseCategory>>(
    "/expense-categories/",
    { params },
  );
  return data;
}

/** POST /api/expense-categories/ */
export async function createExpenseCategory(
  payload: ExpenseCategoryPayload,
): Promise<ExpenseCategory> {
  const { data } = await apiClient.post<ExpenseCategory>("/expense-categories/", payload);
  return data;
}

/** PATCH /api/expense-categories/{id}/ */
export async function updateExpenseCategory(
  id: number,
  payload: Partial<ExpenseCategoryPayload>,
): Promise<ExpenseCategory> {
  const { data } = await apiClient.patch<ExpenseCategory>(`/expense-categories/${id}/`, payload);
  return data;
}

/** DELETE /api/expense-categories/{id}/ — rejected by the backend if any expense uses it. */
export async function deleteExpenseCategory(id: number): Promise<void> {
  await apiClient.delete(`/expense-categories/${id}/`);
}
