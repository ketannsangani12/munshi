/** Mirrors apps.settings.models.PaymentTerm (PaymentTermSerializer). */
export interface PaymentTerm {
  id: number;
  name: string;
  days: number;
  description: string;
  is_default: boolean;
  is_active: boolean;
  /** Human-readable form, e.g. "Due on Invoice Date" / "Due in 1 Day" / "Due in 30 Days". */
  display_label: string;
  created_at: string;
  updated_at: string;
}

/** Payload accepted by POST/PUT/PATCH /api/settings/payment-terms/. */
export interface PaymentTermPayload {
  name: string;
  days: number;
  description: string;
  is_active: boolean;
}
