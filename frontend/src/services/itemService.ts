import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type { Item, ItemListItem, ItemListParams, ItemPayload } from "@/types/item";

/** GET /api/items/ */
export async function listItems(
  params: ItemListParams = {},
): Promise<PaginatedResponse<ItemListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<ItemListItem>>("/items/", { params });
  return data;
}

/** GET /api/items/{id}/ */
export async function getItem(id: number): Promise<Item> {
  const { data } = await apiClient.get<Item>(`/items/${id}/`);
  return data;
}

/** POST /api/items/ */
export async function createItem(payload: ItemPayload): Promise<Item> {
  const { data } = await apiClient.post<Item>("/items/", payload);
  return data;
}

/** PATCH /api/items/{id}/ (partial update — used for edit and for activate/deactivate) */
export async function updateItem(id: number, payload: Partial<ItemPayload>): Promise<Item> {
  const { data } = await apiClient.patch<Item>(`/items/${id}/`, payload);
  return data;
}

/** DELETE /api/items/{id}/ — rejected by the backend if the item has transactions. */
export async function deleteItem(id: number): Promise<void> {
  await apiClient.delete(`/items/${id}/`);
}
