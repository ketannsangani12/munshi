import { apiClient } from "./apiClient";
import type { JobWorkDashboard } from "@/types/jobWorkDashboard";

export const jobWorkDashboardKeys = {
  all: ["job-work", "dashboard"] as const,
  detail: (params: { start_date?: string; end_date?: string; party?: number }) =>
    [...jobWorkDashboardKeys.all, params] as const,
};

export async function getJobWorkDashboard(params: {
  start_date?: string;
  end_date?: string;
  party?: number;
}) {
  const { data } = await apiClient.get<JobWorkDashboard>("/job-work/dashboard/", { params });
  return data;
}
