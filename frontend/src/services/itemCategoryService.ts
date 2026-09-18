import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type { ItemCategory, ItemCategoryPayload } from "@/types/item";

/** GET /api/items/categories/ */
export async function listItemCategories(
  params: { is_active?: boolean; page_size?: number } = {},
): Promise<PaginatedResponse<ItemCategory>> {
  const { data } = await apiClient.get<PaginatedResponse<ItemCategory>>("/items/categories/", {
    params,
  });
  return data;
}

/** POST /api/items/categories/ */
export async function createItemCategory(payload: ItemCategoryPayload): Promise<ItemCategory> {
  const { data } = await apiClient.post<ItemCategory>("/items/categories/", payload);
  return data;
}

/** PATCH /api/items/categories/{id}/ */
export async function updateItemCategory(
  id: number,
  payload: Partial<ItemCategoryPayload>,
): Promise<ItemCategory> {
  const { data } = await apiClient.patch<ItemCategory>(`/items/categories/${id}/`, payload);
  return data;
}

/** DELETE /api/items/categories/{id}/ — rejected by the backend if any item uses it. */
export async function deleteItemCategory(id: number): Promise<void> {
  await apiClient.delete(`/items/categories/${id}/`);
}
