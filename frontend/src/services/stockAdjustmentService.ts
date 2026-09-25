import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  StockAdjustment,
  StockAdjustmentListItem,
  StockAdjustmentListParams,
  StockAdjustmentPayload,
} from "@/types/inventory";

/** GET /api/stock-adjustments/ */
export async function listStockAdjustments(
  params: StockAdjustmentListParams = {},
): Promise<PaginatedResponse<StockAdjustmentListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<StockAdjustmentListItem>>(
    "/stock-adjustments/",
    { params },
  );
  return data;
}

/** GET /api/stock-adjustments/{id}/ */
export async function getStockAdjustment(id: number): Promise<StockAdjustment> {
  const { data } = await apiClient.get<StockAdjustment>(`/stock-adjustments/${id}/`);
  return data;
}

/** POST /api/stock-adjustments/ — always created as DRAFT. */
export async function createStockAdjustment(
  payload: StockAdjustmentPayload,
): Promise<StockAdjustment> {
  const { data } = await apiClient.post<StockAdjustment>("/stock-adjustments/", payload);
  return data;
}

/** PUT /api/stock-adjustments/{id}/ — DRAFT adjustments only. */
export async function updateStockAdjustment(
  id: number,
  payload: StockAdjustmentPayload,
): Promise<StockAdjustment> {
  const { data } = await apiClient.put<StockAdjustment>(`/stock-adjustments/${id}/`, payload);
  return data;
}

/** DELETE /api/stock-adjustments/{id}/ — DRAFT adjustments only. */
export async function deleteStockAdjustment(id: number): Promise<void> {
  await apiClient.delete(`/stock-adjustments/${id}/`);
}

/** POST /api/stock-adjustments/{id}/record/ — DRAFT becomes RECORDED (creates stock movements). */
export async function recordStockAdjustment(id: number): Promise<StockAdjustment> {
  const { data } = await apiClient.post<StockAdjustment>(`/stock-adjustments/${id}/record/`);
  return data;
}

/** POST /api/stock-adjustments/{id}/cancel/ — RECORDED becomes CANCELLED (reverses stock movements). */
export async function cancelStockAdjustment(id: number): Promise<StockAdjustment> {
  const { data } = await apiClient.post<StockAdjustment>(`/stock-adjustments/${id}/cancel/`);
  return data;
}
