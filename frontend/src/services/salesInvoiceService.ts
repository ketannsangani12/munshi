import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  OutstandingInvoice,
  SalesInvoice,
  SalesInvoiceListItem,
  SalesInvoiceListParams,
  SalesInvoicePayload,
} from "@/types/sales";
import type { CreditableInvoice } from "@/types/creditNote";

/** GET /api/sales/invoices/ */
export async function listInvoices(
  params: SalesInvoiceListParams = {},
): Promise<PaginatedResponse<SalesInvoiceListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<SalesInvoiceListItem>>(
    "/sales/invoices/",
    { params },
  );
  return data;
}

/** GET /api/sales/invoices/{id}/ */
export async function getInvoice(id: number): Promise<SalesInvoice> {
  const { data } = await apiClient.get<SalesInvoice>(`/sales/invoices/${id}/`);
  return data;
}

/**
 * GET /api/sales/invoices/outstanding/?party={id} — finalized, non-cancelled
 * invoices with a balance still owed, oldest-due-first. Used by the Payment
 * In allocation table. Unpaginated (a plain array), matching the backend.
 */
export async function getOutstandingInvoices(partyId: number): Promise<OutstandingInvoice[]> {
  const { data } = await apiClient.get<OutstandingInvoice[]>("/sales/invoices/outstanding/", {
    params: { party: partyId },
  });
  return data;
}

/**
 * GET /api/sales/invoices/creditable/?party={id} — finalized, non-cancelled
 * invoices for a customer that a new Credit Note may be created against
 * (deliberately includes fully-paid invoices — see the backend view's
 * docstring). Used by the Credit Note form's Sales Invoice selector.
 */
export async function getCreditableInvoices(partyId: number): Promise<CreditableInvoice[]> {
  const { data } = await apiClient.get<CreditableInvoice[]>("/sales/invoices/creditable/", {
    params: { party: partyId },
  });
  return data;
}

/** POST /api/sales/invoices/ — always created as DRAFT. */
export async function createInvoice(payload: SalesInvoicePayload): Promise<SalesInvoice> {
  const { data } = await apiClient.post<SalesInvoice>("/sales/invoices/", payload);
  return data;
}

/** PUT /api/sales/invoices/{id}/ — DRAFT invoices only. */
export async function updateInvoice(
  id: number,
  payload: SalesInvoicePayload,
): Promise<SalesInvoice> {
  const { data } = await apiClient.put<SalesInvoice>(`/sales/invoices/${id}/`, payload);
  return data;
}

/** DELETE /api/sales/invoices/{id}/ — DRAFT invoices only. */
export async function deleteInvoice(id: number): Promise<void> {
  await apiClient.delete(`/sales/invoices/${id}/`);
}

/** POST /api/sales/invoices/{id}/finalize/ — DRAFT becomes UNPAID. */
export async function finalizeInvoice(id: number): Promise<SalesInvoice> {
  const { data } = await apiClient.post<SalesInvoice>(`/sales/invoices/${id}/finalize/`);
  return data;
}

/** POST /api/sales/invoices/{id}/cancel/ */
export async function cancelInvoice(id: number): Promise<SalesInvoice> {
  const { data } = await apiClient.post<SalesInvoice>(`/sales/invoices/${id}/cancel/`);
  return data;
}

/** POST /api/sales/invoices/{id}/duplicate/ -> a new, independent DRAFT. */
export async function duplicateInvoice(id: number): Promise<SalesInvoice> {
  const { data } = await apiClient.post<SalesInvoice>(`/sales/invoices/${id}/duplicate/`);
  return data;
}

/**
 * GET /api/sales/invoices/{id}/pdf/ — fetches the PDF as a blob (so the
 * Authorization header can be attached) and triggers a browser download.
 */
export async function downloadInvoicePdf(id: number, invoiceNumber: string): Promise<void> {
  const response = await apiClient.get(`/sales/invoices/${id}/pdf/`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${invoiceNumber}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
