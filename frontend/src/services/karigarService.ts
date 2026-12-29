import type { PaginatedResponse } from "@/types/api";
import type { JobWorkListParams } from "@/types/jobWork";
import type { Karigar, KarigarOption, KarigarPayload } from "@/types/karigar";

import { apiClient } from "./apiClient";

const karigarsPath = "/job-work/karigars/";

export const karigarKeys = {
  all: ["job-work", "karigars"] as const,
  list: (params: JobWorkListParams) => [...karigarKeys.all, "list", params] as const,
  detail: (id: number) => [...karigarKeys.all, "detail", id] as const,
  options: () => [...karigarKeys.all, "options"] as const,
};

export async function listKarigars(params: JobWorkListParams): Promise<PaginatedResponse<Karigar>> {
  const { data } = await apiClient.get<PaginatedResponse<Karigar>>(karigarsPath, { params });
  return data;
}

export async function getKarigar(id: number): Promise<Karigar> {
  const { data } = await apiClient.get<Karigar>(`${karigarsPath}${id}/`);
  return data;
}

export async function createKarigar(payload: KarigarPayload): Promise<Karigar> {
  const { data } = await apiClient.post<Karigar>(karigarsPath, payload);
  return data;
}

export async function updateKarigar(
  id: number,
  payload: Partial<KarigarPayload>,
): Promise<Karigar> {
  const { data } = await apiClient.patch<Karigar>(`${karigarsPath}${id}/`, payload);
  return data;
}

export async function listKarigarOptions(): Promise<KarigarOption[]> {
  const { data } = await apiClient.get<KarigarOption[]>(`${karigarsPath}options/`);
  return data;
}
