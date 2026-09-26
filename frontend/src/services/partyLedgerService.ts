import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type { PartyLedgerEntry, PartyLedgerParams, PartyLedgerSummary } from "@/types/partyLedger";

/** GET /api/parties/{id}/ledger/ */
export async function listPartyLedgerEntries(
  partyId: number,
  params: PartyLedgerParams = {},
): Promise<PaginatedResponse<PartyLedgerEntry>> {
  const { data } = await apiClient.get<PaginatedResponse<PartyLedgerEntry>>(
    `/parties/${partyId}/ledger/`,
    { params },
  );
  return data;
}

/** GET /api/parties/{id}/ledger/summary/ */
export async function getPartyLedgerSummary(
  partyId: number,
  params: Pick<PartyLedgerParams, "ledger_type" | "from_date" | "to_date"> = {},
): Promise<PartyLedgerSummary> {
  const { data } = await apiClient.get<PartyLedgerSummary>(`/parties/${partyId}/ledger/summary/`, {
    params,
  });
  return data;
}
