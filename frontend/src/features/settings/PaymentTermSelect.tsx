import { useQuery } from "@tanstack/react-query";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { listPaymentTerms } from "@/services/paymentTermService";

const COMPANY_DEFAULT_VALUE = "__company_default__";

interface PaymentTermSelectProps {
  value: number | null;
  onChange: (paymentTermId: number | null) => void;
  id?: string;
  disabled?: boolean;
  /**
   * Show a "Use Company Default" option (value null) — for the Party form,
   * where leaving a party on the company default is a real, meaningful
   * choice (see apps.settings.services.resolve_payment_term). The Sales
   * Invoice form (and future Purchase Bill form) omit this: an invoice
   * always needs one concrete, resolved term.
   */
  allowCompanyDefault?: boolean;
}

/**
 * Reusable active-payment-term picker, shared by the Party form and the
 * Sales Invoice form (and intended for the future Purchase Bill form) so
 * this dropdown is built once rather than duplicated per module. Payment
 * term lists are small (a handful per company), so a plain dropdown is the
 * right amount of complexity — same reasoning as CategorySelect/UnitSelect.
 */
export function PaymentTermSelect({
  value,
  onChange,
  id,
  disabled = false,
  allowCompanyDefault = false,
}: PaymentTermSelectProps) {
  const { data, isLoading } = useQuery({
    queryKey: ["payment-terms", "select"],
    queryFn: listPaymentTerms,
    staleTime: 60_000,
  });

  const allTerms = data ?? [];
  // Active terms only, except the currently-selected one even if it's since
  // been deactivated — an invoice/party already pointing at it must still
  // be able to display and re-save it (mirrors the backend's queryset
  // scoping in PartyCreateUpdateSerializer/SalesInvoiceCreateUpdateSerializer).
  const terms = allTerms.filter((term) => term.is_active || term.id === value);
  const isEmpty = !isLoading && terms.length === 0 && !allowCompanyDefault;

  const selectValue =
    value === null ? (allowCompanyDefault ? COMPANY_DEFAULT_VALUE : undefined) : String(value);

  return (
    <Select
      value={selectValue}
      onValueChange={(next) => onChange(next === COMPANY_DEFAULT_VALUE ? null : Number(next))}
      disabled={disabled || isLoading || isEmpty}
    >
      <SelectTrigger id={id}>
        <SelectValue
          placeholder={
            isLoading
              ? "Loading payment terms..."
              : isEmpty
                ? "No payment terms yet"
                : "Select a payment term..."
          }
        />
      </SelectTrigger>
      <SelectContent>
        {allowCompanyDefault && (
          <SelectItem value={COMPANY_DEFAULT_VALUE}>Use Company Default</SelectItem>
        )}
        {terms.map((term) => (
          <SelectItem key={term.id} value={String(term.id)}>
            {term.display_label}
            {!term.is_active && " (Inactive)"}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
