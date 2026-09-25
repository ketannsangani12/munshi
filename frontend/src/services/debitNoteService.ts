import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  DebitNote,
  DebitNoteListItem,
  DebitNoteListParams,
  DebitNotePayload,
} from "@/types/debitNote";

/** GET /api/debit-notes/ */
export async function listDebitNotes(
  params: DebitNoteListParams = {},
): Promise<PaginatedResponse<DebitNoteListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<DebitNoteListItem>>("/debit-notes/", {
    params,
  });
  return data;
}

/** GET /api/debit-notes/{id}/ */
export async function getDebitNote(id: number): Promise<DebitNote> {
  const { data } = await apiClient.get<DebitNote>(`/debit-notes/${id}/`);
  return data;
}

/** POST /api/debit-notes/ — always created as DRAFT. */
export async function createDebitNote(payload: DebitNotePayload): Promise<DebitNote> {
  const { data } = await apiClient.post<DebitNote>("/debit-notes/", payload);
  return data;
}

/** PUT /api/debit-notes/{id}/ — DRAFT debit notes only. */
export async function updateDebitNote(id: number, payload: DebitNotePayload): Promise<DebitNote> {
  const { data } = await apiClient.put<DebitNote>(`/debit-notes/${id}/`, payload);
  return data;
}

/** DELETE /api/debit-notes/{id}/ — DRAFT debit notes only. */
export async function deleteDebitNote(id: number): Promise<void> {
  await apiClient.delete(`/debit-notes/${id}/`);
}

/** POST /api/debit-notes/{id}/record/ — DRAFT becomes RECORDED (and immediately adjusted). */
export async function recordDebitNote(id: number): Promise<DebitNote> {
  const { data } = await apiClient.post<DebitNote>(`/debit-notes/${id}/record/`);
  return data;
}

/** POST /api/debit-notes/{id}/cancel/ */
export async function cancelDebitNote(id: number): Promise<DebitNote> {
  const { data } = await apiClient.post<DebitNote>(`/debit-notes/${id}/cancel/`);
  return data;
}

/** POST /api/debit-notes/{id}/duplicate/ -> a new, independent DRAFT. */
export async function duplicateDebitNote(id: number): Promise<DebitNote> {
  const { data } = await apiClient.post<DebitNote>(`/debit-notes/${id}/duplicate/`);
  return data;
}

/**
 * GET /api/debit-notes/{id}/pdf/ — fetches the PDF as a blob (so the
 * Authorization header can be attached) and triggers a browser download.
 */
export async function downloadDebitNotePdf(id: number, debitNoteNumber: string): Promise<void> {
  const response = await apiClient.get(`/debit-notes/${id}/pdf/`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${debitNoteNumber}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
