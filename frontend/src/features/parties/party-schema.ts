import { z } from "zod";

import type { PartyPayload } from "@/types/party";

// Mirrors the format validators on apps.parties.models.Party (backend stays authoritative).
const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$/;
const PAN_RE = /^[A-Z]{5}[0-9]{4}[A-Z]{1}$/;
const INDIA_PINCODE_RE = /^[1-9][0-9]{5}$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** A text field that's required only when a value is actually entered. */
function optionalFormat(regex: RegExp, message: string) {
  return z.string().refine((value) => value === "" || regex.test(value), message);
}

/**
 * One address block (billing or shipping): free-text address, a country
 * pick, a state (validated loosely — see AddressFields.tsx for why it's a
 * select only for India), city, and a pincode whose format is only
 * enforced when the country is India (mirrors the backend's
 * PartyCreateUpdateSerializer.validate(), which applies the same rule).
 */
function addressSchema() {
  return z
    .object({
      address: z.string(),
      city: z.string().max(100),
      state: z.string().max(100),
      pincode: z.string().max(10),
      country: z.string().max(100),
    })
    .refine(
      (value) =>
        value.pincode === "" ||
        !(value.country === "" || value.country === "India") ||
        INDIA_PINCODE_RE.test(value.pincode),
      { message: "Enter a valid 6-digit pincode.", path: ["pincode"] },
    );
}

/**
 * A non-negative number field, paired with ``{ valueAsNumber: true }`` on
 * the corresponding ``register()`` call so the raw DOM string is parsed to
 * a number before validation. (Deliberately not ``z.coerce.number()`` —
 * that gives the schema a different input/output type in zod 4, which
 * @hookform/resolvers' zodResolver cannot type against a plain
 * ``useForm<T>()`` without extra generics.)
 */
function nonNegativeNumber(message: string) {
  return z
    .number()
    .refine((value) => !Number.isNaN(value), "Enter a valid number.")
    .refine((value) => value >= 0, message);
}

export const partySchema = z.object({
  name: z.string().trim().min(1, "Party name is required.").max(255),
  party_type: z.enum(["CUSTOMER", "SUPPLIER", "BOTH"]),
  contact_person: z.string().max(150),
  phone: z.string().max(20),
  alternate_phone: z.string().max(20),
  email: optionalFormat(EMAIL_RE, "Enter a valid email address."),
  billing: addressSchema(),
  shipping: addressSchema(),
  gstin: optionalFormat(GSTIN_RE, "Enter a valid 15-character GSTIN."),
  pan: optionalFormat(PAN_RE, "Enter a valid 10-character PAN."),
  opening_balance: nonNegativeNumber("Opening balance cannot be negative."),
  opening_balance_type: z.enum(["RECEIVABLE", "PAYABLE"]),
  opening_balance_date: z.string().nullable(),
  credit_limit: nonNegativeNumber("Credit limit cannot be negative."),
  /** null = use the company default payment term — see PaymentTermSelect. */
  payment_term: z.number().int().positive().nullable(),
  notes: z.string(),
  is_active: z.boolean(),
});

export type PartyFormValues = z.infer<typeof partySchema>;
export type PartyAddressFormValues = PartyFormValues["billing"];

const EMPTY_ADDRESS: PartyAddressFormValues = {
  address: "",
  city: "",
  state: "",
  pincode: "",
  country: "India",
};

export const PARTY_FORM_DEFAULTS: PartyFormValues = {
  name: "",
  party_type: "CUSTOMER",
  contact_person: "",
  phone: "",
  alternate_phone: "",
  email: "",
  billing: { ...EMPTY_ADDRESS },
  shipping: { ...EMPTY_ADDRESS },
  gstin: "",
  pan: "",
  opening_balance: 0,
  opening_balance_type: "RECEIVABLE",
  opening_balance_date: null,
  credit_limit: 0,
  payment_term: null,
  notes: "",
  is_active: true,
};

/** Flattens the form's nested billing/shipping blocks to the API's flat field names. */
export function toPartyPayload(values: PartyFormValues): PartyPayload {
  return {
    name: values.name,
    party_type: values.party_type,
    contact_person: values.contact_person,
    phone: values.phone,
    alternate_phone: values.alternate_phone,
    email: values.email,
    billing_address: values.billing.address,
    billing_city: values.billing.city,
    billing_state: values.billing.state,
    billing_pincode: values.billing.pincode,
    billing_country: values.billing.country,
    shipping_address: values.shipping.address,
    shipping_city: values.shipping.city,
    shipping_state: values.shipping.state,
    shipping_pincode: values.shipping.pincode,
    shipping_country: values.shipping.country,
    gstin: values.gstin,
    pan: values.pan,
    opening_balance: values.opening_balance,
    opening_balance_type: values.opening_balance_type,
    opening_balance_date: values.opening_balance_date || null,
    credit_limit: values.credit_limit,
    payment_term: values.payment_term,
    notes: values.notes,
    is_active: values.is_active,
  };
}
