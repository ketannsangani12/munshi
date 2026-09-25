import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  CreditNote,
  CreditNoteListItem,
  CreditNoteListParams,
  CreditNotePayload,
} from "@/types/creditNote";

/** GET /api/credit-notes/ */
export async function listCreditNotes(
  params: CreditNoteListParams = {},
): Promise<PaginatedResponse<CreditNoteListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<CreditNoteListItem>>("/credit-notes/", {
    params,
  });
  return data;
}

/** GET /api/credit-notes/{id}/ */
export async function getCreditNote(id: number): Promise<CreditNote> {
  const { data } = await apiClient.get<CreditNote>(`/credit-notes/${id}/`);
  return data;
}

/** POST /api/credit-notes/ — always created as DRAFT. */
export async function createCreditNote(payload: CreditNotePayload): Promise<CreditNote> {
  const { data } = await apiClient.post<CreditNote>("/credit-notes/", payload);
  return data;
}

/** PUT /api/credit-notes/{id}/ — DRAFT credit notes only. */
export async function updateCreditNote(
  id: number,
  payload: CreditNotePayload,
): Promise<CreditNote> {
  const { data } = await apiClient.put<CreditNote>(`/credit-notes/${id}/`, payload);
  return data;
}

/** DELETE /api/credit-notes/{id}/ — DRAFT credit notes only. */
export async function deleteCreditNote(id: number): Promise<void> {
  await apiClient.delete(`/credit-notes/${id}/`);
}

/** POST /api/credit-notes/{id}/record/ — DRAFT becomes RECORDED (and immediately adjusted). */
export async function recordCreditNote(id: number): Promise<CreditNote> {
  const { data } = await apiClient.post<CreditNote>(`/credit-notes/${id}/record/`);
  return data;
}

/** POST /api/credit-notes/{id}/cancel/ */
export async function cancelCreditNote(id: number): Promise<CreditNote> {
  const { data } = await apiClient.post<CreditNote>(`/credit-notes/${id}/cancel/`);
  return data;
}

/** POST /api/credit-notes/{id}/duplicate/ -> a new, independent DRAFT. */
export async function duplicateCreditNote(id: number): Promise<CreditNote> {
  const { data } = await apiClient.post<CreditNote>(`/credit-notes/${id}/duplicate/`);
  return data;
}

/**
 * GET /api/credit-notes/{id}/pdf/ — fetches the PDF as a blob (so the
 * Authorization header can be attached) and triggers a browser download.
 */
export async function downloadCreditNotePdf(id: number, creditNoteNumber: string): Promise<void> {
  const response = await apiClient.get(`/credit-notes/${id}/pdf/`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${creditNoteNumber}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
