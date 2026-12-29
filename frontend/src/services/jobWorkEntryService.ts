import type { PaginatedResponse } from "@/types/api";
import type {
  JobWorkEntry,
  JobWorkEntryListParams,
  JobWorkEntryPayload,
} from "@/types/jobWorkEntry";

import { apiClient } from "./apiClient";

const entriesPath = "/job-work/entries/";

export const entryKeys = {
  all: ["job-work", "entries"] as const,
  list: (params: JobWorkEntryListParams) => [...entryKeys.all, "list", params] as const,
  detail: (id: number) => [...entryKeys.all, "detail", id] as const,
};

export async function listJobWorkEntries(params: JobWorkEntryListParams) {
  const { data } = await apiClient.get<PaginatedResponse<JobWorkEntry>>(entriesPath, { params });
  return data;
}

export async function getJobWorkEntry(id: number) {
  const { data } = await apiClient.get<JobWorkEntry>(`${entriesPath}${id}/`);
  return data;
}

export async function createJobWorkEntry(payload: JobWorkEntryPayload) {
  const { data } = await apiClient.post<JobWorkEntry>(entriesPath, payload);
  return data;
}

export async function createMachineJobWorkEntry(
  machineId: number,
  payload: JobWorkEntryPayload & { karigar: number },
) {
  const { data } = await apiClient.post<JobWorkEntry>(
    `/job-work/machines/${machineId}/entries/`,
    payload,
  );
  return data;
}

export async function updateJobWorkEntry(id: number, payload: Partial<JobWorkEntryPayload>) {
  const { data } = await apiClient.patch<JobWorkEntry>(`${entriesPath}${id}/`, payload);
  return data;
}
