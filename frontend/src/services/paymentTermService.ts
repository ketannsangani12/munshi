import { apiClient } from "./apiClient";
import type { PaymentTerm, PaymentTermPayload } from "@/types/paymentTerm";

/** GET /api/settings/payment-terms/ — unpaginated (a plain array), matching the backend. */
export async function listPaymentTerms(): Promise<PaymentTerm[]> {
  const { data } = await apiClient.get<PaymentTerm[]>("/settings/payment-terms/");
  return data;
}

/** POST /api/settings/payment-terms/ — never created as the default. */
export async function createPaymentTerm(payload: PaymentTermPayload): Promise<PaymentTerm> {
  const { data } = await apiClient.post<PaymentTerm>("/settings/payment-terms/", payload);
  return data;
}

/** PATCH /api/settings/payment-terms/{id}/ */
export async function updatePaymentTerm(
  id: number,
  payload: Partial<PaymentTermPayload>,
): Promise<PaymentTerm> {
  const { data } = await apiClient.patch<PaymentTerm>(`/settings/payment-terms/${id}/`, payload);
  return data;
}

/** DELETE /api/settings/payment-terms/{id}/ — rejected if it's the default, or in use. */
export async function deletePaymentTerm(id: number): Promise<void> {
  await apiClient.delete(`/settings/payment-terms/${id}/`);
}

/** POST /api/settings/payment-terms/{id}/set-default/ */
export async function setDefaultPaymentTerm(id: number): Promise<PaymentTerm> {
  const { data } = await apiClient.post<PaymentTerm>(`/settings/payment-terms/${id}/set-default/`);
  return data;
}
