import { apiClient } from "./apiClient";
import type { DashboardData } from "@/types/dashboard";

/** GET /api/reports/dashboard/ — the current financial year's snapshot. */
export async function getDashboard(): Promise<DashboardData> {
  const { data } = await apiClient.get<DashboardData>("/reports/dashboard/");
  return data;
}
