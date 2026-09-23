import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  PurchaseBill,
  PurchaseBillListItem,
  PurchaseBillListParams,
  PurchaseBillPayload,
} from "@/types/purchaseBill";

/** GET /api/purchase-bills/ */
export async function listPurchaseBills(
  params: PurchaseBillListParams = {},
): Promise<PaginatedResponse<PurchaseBillListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<PurchaseBillListItem>>(
    "/purchase-bills/",
    { params },
  );
  return data;
}

/** GET /api/purchase-bills/{id}/ */
export async function getPurchaseBill(id: number): Promise<PurchaseBill> {
  const { data } = await apiClient.get<PurchaseBill>(`/purchase-bills/${id}/`);
  return data;
}

/** POST /api/purchase-bills/ — always created as DRAFT. */
export async function createPurchaseBill(payload: PurchaseBillPayload): Promise<PurchaseBill> {
  const { data } = await apiClient.post<PurchaseBill>("/purchase-bills/", payload);
  return data;
}

/** PUT /api/purchase-bills/{id}/ — DRAFT bills only. */
export async function updatePurchaseBill(
  id: number,
  payload: PurchaseBillPayload,
): Promise<PurchaseBill> {
  const { data } = await apiClient.put<PurchaseBill>(`/purchase-bills/${id}/`, payload);
  return data;
}

/** DELETE /api/purchase-bills/{id}/ — DRAFT bills only. */
export async function deletePurchaseBill(id: number): Promise<void> {
  await apiClient.delete(`/purchase-bills/${id}/`);
}

/** POST /api/purchase-bills/{id}/finalize/ — DRAFT becomes UNPAID. */
export async function finalizePurchaseBill(id: number): Promise<PurchaseBill> {
  const { data } = await apiClient.post<PurchaseBill>(`/purchase-bills/${id}/finalize/`);
  return data;
}

/** POST /api/purchase-bills/{id}/cancel/ */
export async function cancelPurchaseBill(id: number): Promise<PurchaseBill> {
  const { data } = await apiClient.post<PurchaseBill>(`/purchase-bills/${id}/cancel/`);
  return data;
}

/** POST /api/purchase-bills/{id}/duplicate/ -> a new, independent DRAFT. */
export async function duplicatePurchaseBill(id: number): Promise<PurchaseBill> {
  const { data } = await apiClient.post<PurchaseBill>(`/purchase-bills/${id}/duplicate/`);
  return data;
}

/**
 * GET /api/purchase-bills/{id}/pdf/ — fetches the PDF as a blob (so the
 * Authorization header can be attached) and triggers a browser download.
 */
export async function downloadPurchaseBillPdf(id: number, billNumber: string): Promise<void> {
  const response = await apiClient.get(`/purchase-bills/${id}/pdf/`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${billNumber}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
