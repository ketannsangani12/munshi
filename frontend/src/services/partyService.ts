import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  Party,
  PartyLedgerResponse,
  PartyListItem,
  PartyListParams,
  PartyPayload,
} from "@/types/party";

/** GET /api/parties/ */
export async function listParties(
  params: PartyListParams = {},
): Promise<PaginatedResponse<PartyListItem>> {
  const { data } = await apiClient.get<PaginatedResponse<PartyListItem>>("/parties/", { params });
  return data;
}

/** GET /api/parties/{id}/ */
export async function getParty(id: number): Promise<Party> {
  const { data } = await apiClient.get<Party>(`/parties/${id}/`);
  return data;
}

/** POST /api/parties/ */
export async function createParty(payload: PartyPayload): Promise<Party> {
  const { data } = await apiClient.post<Party>("/parties/", payload);
  return data;
}

/** PATCH /api/parties/{id}/ (partial update — used for edit and for activate/deactivate) */
export async function updateParty(id: number, payload: Partial<PartyPayload>): Promise<Party> {
  const { data } = await apiClient.patch<Party>(`/parties/${id}/`, payload);
  return data;
}

/** DELETE /api/parties/{id}/ — rejected by the backend if the party has transactions. */
export async function deleteParty(id: number): Promise<void> {
  await apiClient.delete(`/parties/${id}/`);
}

/** GET /api/parties/{id}/ledger/ */
export async function getPartyLedger(id: number): Promise<PartyLedgerResponse> {
  const { data } = await apiClient.get<PartyLedgerResponse>(`/parties/${id}/ledger/`);
  return data;
}
