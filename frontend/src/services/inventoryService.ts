import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  InventoryListItem,
  InventoryListParams,
  StockDetail,
  StockMovementListParams,
  StockMovementRow,
} from "@/types/inventory";

/** GET /api/inventory/ */
export async function listInventory(
  params: InventoryListParams = {},
): Promise<PaginatedResponse<InventoryListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<InventoryListItem>>("/inventory/", {
    params,
  });
  return data;
}

/** GET /api/inventory/{itemId}/ */
export async function getStockDetail(itemId: number): Promise<StockDetail> {
  const { data } = await apiClient.get<StockDetail>(`/inventory/${itemId}/`);
  return data;
}

/** GET /api/inventory/{itemId}/movements/ */
export async function listStockMovements(
  itemId: number,
  params: StockMovementListParams = {},
): Promise<PaginatedResponse<StockMovementRow>> {
  const { data } = await apiClient.get<PaginatedResponse<StockMovementRow>>(
    `/inventory/${itemId}/movements/`,
    { params },
  );
  return data;
}
