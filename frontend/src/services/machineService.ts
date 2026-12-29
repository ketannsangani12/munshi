import type { PaginatedResponse } from "@/types/api";
import type { JobWorkListParams } from "@/types/jobWork";
import type { Machine, MachineOption, MachinePayload } from "@/types/machine";

import { apiClient } from "./apiClient";

const machinesPath = "/job-work/machines/";

export const machineKeys = {
  all: ["job-work", "machines"] as const,
  list: (params: JobWorkListParams) => [...machineKeys.all, "list", params] as const,
  detail: (id: number) => [...machineKeys.all, "detail", id] as const,
  options: () => [...machineKeys.all, "options"] as const,
};

export async function listAvailableMachineOptions(): Promise<MachineOption[]> {
  const { data } = await apiClient.get<MachineOption[]>(`${machinesPath}options/`, {
    params: { available_for_assignment: true },
  });
  return data;
}

export async function listMachines(params: JobWorkListParams): Promise<PaginatedResponse<Machine>> {
  const { data } = await apiClient.get<PaginatedResponse<Machine>>(machinesPath, { params });
  return data;
}

export async function getMachine(id: number): Promise<Machine> {
  const { data } = await apiClient.get<Machine>(`${machinesPath}${id}/`);
  return data;
}

export async function createMachine(payload: MachinePayload): Promise<Machine> {
  const { data } = await apiClient.post<Machine>(machinesPath, payload);
  return data;
}

export async function updateMachine(
  id: number,
  payload: Partial<MachinePayload>,
): Promise<Machine> {
  const { data } = await apiClient.patch<Machine>(`${machinesPath}${id}/`, payload);
  return data;
}
