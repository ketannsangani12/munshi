import type { PaginatedResponse } from "@/types/api";
import type { JobWorkDelivery, JobWorkDeliveryPayload } from "@/types/jobWorkDelivery";

import { apiClient } from "./apiClient";

export const deliveryKeys = {
  all: ["job-work", "deliveries"] as const,
  list: (entry: number) => [...deliveryKeys.all, entry] as const,
};

export async function listDeliveries(entry: number) {
  const { data } = await apiClient.get<PaginatedResponse<JobWorkDelivery>>(
    `/job-work/entries/${entry}/deliveries/`,
  );
  return data;
}

export async function createDelivery(entry: number, payload: JobWorkDeliveryPayload) {
  const { data } = await apiClient.post<JobWorkDelivery>(
    `/job-work/entries/${entry}/deliveries/`,
    payload,
  );
  return data;
}
