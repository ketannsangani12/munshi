import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type { Unit, UnitPayload } from "@/types/item";

/** GET /api/items/units/ */
export async function listUnits(
  params: { is_active?: boolean; page_size?: number } = {},
): Promise<PaginatedResponse<Unit>> {
  const { data } = await apiClient.get<PaginatedResponse<Unit>>("/items/units/", { params });
  return data;
}

/** POST /api/items/units/ */
export async function createUnit(payload: UnitPayload): Promise<Unit> {
  const { data } = await apiClient.post<Unit>("/items/units/", payload);
  return data;
}

/** PATCH /api/items/units/{id}/ */
export async function updateUnit(id: number, payload: Partial<UnitPayload>): Promise<Unit> {
  const { data } = await apiClient.patch<Unit>(`/items/units/${id}/`, payload);
  return data;
}

/** DELETE /api/items/units/{id}/ — rejected by the backend if any item uses it. */
export async function deleteUnit(id: number): Promise<void> {
  await apiClient.delete(`/items/units/${id}/`);
}
