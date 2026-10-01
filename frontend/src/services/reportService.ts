import axios from "axios";

import { apiClient } from "./apiClient";
import type { ReportDefinition, ReportQueryParams, ReportResponse } from "@/types/report";

/** GET /api/reports/ — every report's definition (columns, summary fields, filters). */
export async function listReports(): Promise<ReportDefinition[]> {
  const { data } = await apiClient.get<{ results: ReportDefinition[] }>("/reports/");
  return data.results;
}

/** GET /api/reports/{slug}/ — one page of rows plus summary/sections over all matching rows. */
export async function getReport(slug: string, params: ReportQueryParams): Promise<ReportResponse> {
  const { data } = await apiClient.get<ReportResponse>(`/reports/${slug}/`, { params });
  return data;
}

/**
 * GET /api/reports/{slug}/{pdf|csv}/ — the complete filtered dataset as a
 * file download, or (``open``) shown in a new tab for printing.
 */
export async function downloadReport(
  slug: string,
  format: "pdf" | "csv",
  params: ReportQueryParams,
  fileName: string,
  { open = false }: { open?: boolean } = {},
): Promise<void> {
  // Opened synchronously, inside the click, so popup blockers allow it.
  const printWindow = open ? window.open("", "_blank") : null;
  let response;
  try {
    response = await apiClient.get(`/reports/${slug}/${format}/`, { params, responseType: "blob" });
  } catch (error) {
    // A blob request's error body arrives as a Blob too; decode it back into
    // the standard error envelope so toApiError shows the server's message.
    if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
      try {
        error.response.data = JSON.parse(await error.response.data.text());
      } catch {
        // Not JSON — leave it; toApiError falls back to a generic message.
      }
    }
    printWindow?.close();
    throw error;
  }
  if (printWindow) {
    // Not revoked here: the new tab needs it. It's released with this page.
    printWindow.location.href = URL.createObjectURL(response.data as Blob);
    return;
  }
  const url = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
