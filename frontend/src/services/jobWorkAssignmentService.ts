import type { PaginatedResponse } from "@/types/api";
import type {
  JobWorkAssignment,
  JobWorkAssignmentPayload,
  JobWorkHistory,
} from "@/types/jobWorkAssignment";

import { apiClient } from "./apiClient";

const entries = "/job-work/entries";
const assignments = "/job-work/assignments";

export const assignmentKeys = {
  all: ["job-work", "assignments"] as const,
  list: (entry: number, page: number, status?: JobWorkAssignment["status"]) =>
    [...assignmentKeys.all, entry, "list", page, status] as const,
  history: (entry: number, page: number) =>
    [...assignmentKeys.all, entry, "history", page] as const,
  detail: (id: number) => [...assignmentKeys.all, "detail", id] as const,
};

export const assignmentPageSize = 25;

export async function listAssignments(
  entry: number,
  page: number,
  status?: JobWorkAssignment["status"],
) {
  const { data } = await apiClient.get<PaginatedResponse<JobWorkAssignment>>(
    `${entries}/${entry}/assignments/`,
    {
      params: { page, page_size: assignmentPageSize, status },
    },
  );
  return data;
}

export async function listAssignmentHistory(entry: number, page: number) {
  const { data } = await apiClient.get<PaginatedResponse<JobWorkHistory>>(
    `${entries}/${entry}/history/`,
    {
      params: { page, page_size: assignmentPageSize },
    },
  );
  return data;
}

export async function getAssignment(id: number) {
  const { data } = await apiClient.get<JobWorkAssignment>(`${assignments}/${id}/`);
  return data;
}

export async function createAssignment(entry: number, payload: JobWorkAssignmentPayload) {
  const { data } = await apiClient.post<JobWorkAssignment>(
    `${entries}/${entry}/assignments/`,
    payload,
  );
  return data;
}

export async function updateAssignment(id: number, payload: JobWorkAssignmentPayload) {
  const { data } = await apiClient.patch<JobWorkAssignment>(`${assignments}/${id}/`, payload);
  return data;
}

export async function cancelAssignment(id: number, cancellation_reason: string) {
  const { data } = await apiClient.post<JobWorkAssignment>(`${assignments}/${id}/cancel/`, {
    cancellation_reason,
  });
  return data;
}

export async function completeProduction(id: number, completionDate: string) {
  const { data } = await apiClient.post<JobWorkAssignment>(
    `${assignments}/${id}/complete-production/`,
    { completion_date: completionDate },
  );
  return data;
}

export async function markAssignmentReady(id: number) {
  const { data } = await apiClient.post<JobWorkAssignment>(`${assignments}/${id}/ready-to-deliver/`);
  return data;
}
