import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  PaymentOut,
  PaymentOutListItem,
  PaymentOutListParams,
  PaymentOutPayload,
} from "@/types/payment";

/** GET /api/payments/out/ */
export async function listPaymentsOut(
  params: PaymentOutListParams = {},
): Promise<PaginatedResponse<PaymentOutListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<PaymentOutListItem>>("/payments/out/", {
    params,
  });
  return data;
}

/** GET /api/payments/out/{id}/ */
export async function getPaymentOut(id: number): Promise<PaymentOut> {
  const { data } = await apiClient.get<PaymentOut>(`/payments/out/${id}/`);
  return data;
}

/** POST /api/payments/out/ — always created as DRAFT. */
export async function createPaymentOut(payload: PaymentOutPayload): Promise<PaymentOut> {
  const { data } = await apiClient.post<PaymentOut>("/payments/out/", payload);
  return data;
}

/** PUT /api/payments/out/{id}/ — DRAFT payments only. */
export async function updatePaymentOut(
  id: number,
  payload: PaymentOutPayload,
): Promise<PaymentOut> {
  const { data } = await apiClient.put<PaymentOut>(`/payments/out/${id}/`, payload);
  return data;
}

/** DELETE /api/payments/out/{id}/ — DRAFT payments only. */
export async function deletePaymentOut(id: number): Promise<void> {
  await apiClient.delete(`/payments/out/${id}/`);
}

/** POST /api/payments/out/{id}/pay/ — DRAFT becomes PAID; allocations take effect. */
export async function payPaymentOut(id: number): Promise<PaymentOut> {
  const { data } = await apiClient.post<PaymentOut>(`/payments/out/${id}/pay/`);
  return data;
}

/** POST /api/payments/out/{id}/cancel/ — PAID becomes CANCELLED; bills recalculated. */
export async function cancelPaymentOut(id: number): Promise<PaymentOut> {
  const { data } = await apiClient.post<PaymentOut>(`/payments/out/${id}/cancel/`);
  return data;
}

/**
 * GET /api/payments/out/{id}/pdf/ — fetches the receipt PDF as a blob (so
 * the Authorization header can be attached) and triggers a browser download.
 */
export async function downloadPaymentOutReceiptPdf(
  id: number,
  paymentNumber: string,
): Promise<void> {
  const response = await apiClient.get(`/payments/out/${id}/pdf/`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${paymentNumber}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
