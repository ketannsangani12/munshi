export type BusinessType =
  "RETAIL" | "WHOLESALE" | "DISTRIBUTOR" | "MANUFACTURER" | "SERVICE" | "OTHER";

export const BUSINESS_TYPE_LABELS: Record<BusinessType, string> = {
  RETAIL: "Retail",
  WHOLESALE: "Wholesale",
  DISTRIBUTOR: "Distributor",
  MANUFACTURER: "Manufacturer",
  SERVICE: "Service",
  OTHER: "Other",
};

export interface CompanyAdditionalField {
  label: string;
  value: string;
  show_on_invoice: boolean;
}

/** GET /api/company/ — the signed-in user's firm profile. */
export interface CompanyProfile {
  name: string;
  gstin: string;
  phone: string;
  email: string;
  address: string;
  pincode: string;
  state: string;
  business_type: BusinessType | "";
  business_category: string;
  description: string;
  logo_url: string | null;
  signature_url: string | null;
  additional_fields: CompanyAdditionalField[];
}

export type CompanyProfilePayload = Omit<CompanyProfile, "logo_url" | "signature_url">;

/** Image changes for a save: a new file, a removal, or nothing. */
export interface CompanyImageChanges {
  logo?: File | null;
  signature?: File | null;
}
