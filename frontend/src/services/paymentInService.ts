import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  PaymentIn,
  PaymentInListItem,
  PaymentInListParams,
  PaymentInPayload,
} from "@/types/payment";

/** GET /api/payments/in/ */
export async function listPaymentsIn(
  params: PaymentInListParams = {},
): Promise<PaginatedResponse<PaymentInListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<PaymentInListItem>>("/payments/in/", {
    params,
  });
  return data;
}

/** GET /api/payments/in/{id}/ */
export async function getPaymentIn(id: number): Promise<PaymentIn> {
  const { data } = await apiClient.get<PaymentIn>(`/payments/in/${id}/`);
  return data;
}

/** POST /api/payments/in/ — always created as DRAFT. */
export async function createPaymentIn(payload: PaymentInPayload): Promise<PaymentIn> {
  const { data } = await apiClient.post<PaymentIn>("/payments/in/", payload);
  return data;
}

/** PUT /api/payments/in/{id}/ — DRAFT payments only. */
export async function updatePaymentIn(id: number, payload: PaymentInPayload): Promise<PaymentIn> {
  const { data } = await apiClient.put<PaymentIn>(`/payments/in/${id}/`, payload);
  return data;
}

/** DELETE /api/payments/in/{id}/ — DRAFT payments only. */
export async function deletePaymentIn(id: number): Promise<void> {
  await apiClient.delete(`/payments/in/${id}/`);
}

/** POST /api/payments/in/{id}/receive/ — DRAFT becomes RECEIVED; allocations take effect. */
export async function receivePaymentIn(id: number): Promise<PaymentIn> {
  const { data } = await apiClient.post<PaymentIn>(`/payments/in/${id}/receive/`);
  return data;
}

/** POST /api/payments/in/{id}/cancel/ — RECEIVED becomes CANCELLED; invoices recalculated. */
export async function cancelPaymentIn(id: number): Promise<PaymentIn> {
  const { data } = await apiClient.post<PaymentIn>(`/payments/in/${id}/cancel/`);
  return data;
}

/**
 * GET /api/payments/in/{id}/pdf/ — fetches the receipt PDF as a blob (so the
 * Authorization header can be attached) and triggers a browser download.
 */
export async function downloadPaymentReceiptPdf(id: number, paymentNumber: string): Promise<void> {
  const response = await apiClient.get(`/payments/in/${id}/pdf/`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${paymentNumber}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
