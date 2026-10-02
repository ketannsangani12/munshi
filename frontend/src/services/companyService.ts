import { apiClient } from "./apiClient";
import type { CompanyImageChanges, CompanyProfile, CompanyProfilePayload } from "@/types/company";

/** GET /api/company/ */
export async function getCompanyProfile(): Promise<CompanyProfile> {
  const { data } = await apiClient.get<CompanyProfile>("/company/");
  return data;
}

/**
 * PATCH /api/company/ — details as JSON; then, only if a logo/signature
 * changed, a multipart PATCH for the images (``null`` removes one).
 */
export async function updateCompanyProfile(
  payload: CompanyProfilePayload,
  images: CompanyImageChanges = {},
): Promise<CompanyProfile> {
  let { data } = await apiClient.patch<CompanyProfile>("/company/", payload);

  const form = new FormData();
  for (const key of ["logo", "signature"] as const) {
    const change = images[key];
    if (change instanceof File) form.append(key, change);
    else if (change === null) form.append(`remove_${key}`, "true");
  }
  if ([...form.keys()].length) {
    ({ data } = await apiClient.patch<CompanyProfile>("/company/", form, {
      // The client defaults to JSON; let the browser set the multipart boundary.
      headers: { "Content-Type": "multipart/form-data" },
    }));
  }
  return data;
}
