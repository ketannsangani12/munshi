import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";

import { PeriodFilter } from "@/components/common/PeriodFilter";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ItemSelect } from "@/features/items/ItemSelect";
import { PartySelect } from "@/features/parties/PartySelect";
import { listBankAccounts } from "@/services/bankAccountService";
import { listExpenseCategories } from "@/services/expenseCategoryService";
import { listItemCategories } from "@/services/itemCategoryService";
import type { ReportDefinition, ReportFilterSpec } from "@/types/report";

const ALL = "__all__";

/** The period filter's "everything" option, named for what each report lists. */
const ALL_PERIOD_LABELS: Record<string, string> = {
  sales: "All Sale Invoices",
  purchases: "All Purchase Bills",
  "day-book": "All Transactions",
  "all-transactions": "All Transactions",
  "payment-in": "All Payments",
  "payment-out": "All Payments",
  expenses: "All Expenses",
  "sale-aging": "All Sale Invoices",
  "purchase-aging": "All Purchase Bills",
};

interface ReportFiltersProps {
  definition: ReportDefinition;
  /** Committed filter values by parameter name ("" or missing = not applied). */
  values: Record<string, string>;
  /** Display names for id filters restored from the URL (from the API's applied_filters). */
  labels: Record<string, string>;
  search: string;
  onSearchChange: (value: string) => void;
  onChange: (name: string, value: string) => void;
  onReset: () => void;
}

/** Renders exactly the filters the report declares, reusing the app's existing pickers. */
export function ReportFilters({
  definition,
  values,
  labels,
  search,
  onSearchChange,
  onChange,
  onReset,
}: ReportFiltersProps) {
  const has = (name: string) => definition.filters.some((spec) => spec.name === name);
  const choiceFilters = definition.filters.filter((spec) => spec.choices.length > 0);
  const isFiltered = Object.values(values).some(Boolean) || search !== "";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
      {(has("from_date") || has("to_date")) && (
        <PeriodFilter
          fromDate={values.from_date ?? ""}
          toDate={values.to_date ?? ""}
          allLabel={ALL_PERIOD_LABELS[definition.slug] ?? "All Dates"}
          onChange={(fromDate, toDate) => {
            onChange("from_date", fromDate);
            onChange("to_date", toDate);
          }}
        />
      )}

      {has("as_of_date") && (
        <DatePicker
          value={values.as_of_date ?? ""}
          onChange={(value) => onChange("as_of_date", value)}
          placeholder="As of (today)"
          className="sm:w-44"
          aria-label="As of date"
        />
      )}

      {has("party") && (
        <Clearable active={Boolean(values.party)} onClear={() => onChange("party", "")}>
          <PartySelect
            value={values.party ? Number(values.party) : null}
            onChange={(partyId) => onChange("party", partyId ? String(partyId) : "")}
            filterType={definition.party_type ?? undefined}
            valueLabel={labels.party}
            placeholder={
              definition.party_type === "SUPPLIER"
                ? "All suppliers"
                : definition.party_type === "CUSTOMER"
                  ? "All customers"
                  : "All parties"
            }
          />
        </Clearable>
      )}

      {has("item") && (
        <Clearable active={Boolean(values.item)} onClear={() => onChange("item", "")}>
          <ItemSelect
            value={values.item ? Number(values.item) : null}
            onChange={(itemId) => onChange("item", itemId ? String(itemId) : "")}
            trackInventoryOnly={definition.slug === "stock"}
            valueLabel={labels.item}
            placeholder="All items"
          />
        </Clearable>
      )}

      {has("bank_account") && (
        <BankAccountFilter
          value={values.bank_account ?? ""}
          onChange={(v) => onChange("bank_account", v)}
        />
      )}

      {has("category") && (
        <CategoryFilter
          kind={definition.slug === "stock" ? "item" : "expense"}
          value={values.category ?? ""}
          onChange={(v) => onChange("category", v)}
        />
      )}

      {choiceFilters.map((spec) => (
        <ChoiceFilter
          key={spec.name}
          spec={spec}
          value={values[spec.name] ?? ""}
          onChange={(v) => onChange(spec.name, v)}
        />
      ))}

      {has("gst_rate") && (
        <Input
          // Remount on external reset so the uncontrolled input clears too.
          key={values.gst_rate ?? ""}
          type="number"
          min={0}
          max={100}
          step="0.01"
          defaultValue={values.gst_rate ?? ""}
          placeholder="GST rate %"
          aria-label="GST rate"
          className="sm:w-32"
          onBlur={(e) => onChange("gst_rate", e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") onChange("gst_rate", e.currentTarget.value);
          }}
        />
      )}

      {has("search") && (
        <Input
          placeholder="Search..."
          aria-label="Search"
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          className="sm:max-w-xs"
        />
      )}

      {definition.orderings.length > 0 && (
        <Select
          value={values.ordering || definition.default_ordering || undefined}
          onValueChange={(value) => onChange("ordering", value)}
        >
          <SelectTrigger className="sm:w-52" aria-label="Sort by">
            <SelectValue placeholder="Sort by" />
          </SelectTrigger>
          <SelectContent>
            {definition.orderings.map((ordering) => (
              <SelectItem key={ordering.value} value={ordering.value}>
                {ordering.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}

      {isFiltered && (
        <Button variant="ghost" size="sm" onClick={onReset}>
          <X className="size-4" />
          Reset
        </Button>
      )}
    </div>
  );
}

function Clearable({
  active,
  onClear,
  children,
}: {
  active: boolean;
  onClear: () => void;
  children: ReactNode;
}) {
  return (
    <div className="flex items-center gap-1 sm:w-56">
      <div className="min-w-0 flex-1">{children}</div>
      {active && (
        <Button
          variant="ghost"
          size="icon"
          className="size-8 shrink-0"
          onClick={onClear}
          aria-label="Clear"
        >
          <X className="size-4" />
        </Button>
      )}
    </div>
  );
}

function ChoiceFilter({
  spec,
  value,
  onChange,
}: {
  spec: ReportFilterSpec;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Select value={value || ALL} onValueChange={(next) => onChange(next === ALL ? "" : next)}>
      <SelectTrigger className="sm:w-48" aria-label={spec.label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>All — {spec.label.toLowerCase()}</SelectItem>
        {spec.choices.map((choice) => (
          <SelectItem key={choice.value} value={choice.value}>
            {choice.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function BankAccountFilter({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  // Every account, inactive ones included — their history is still reportable.
  const { data: accounts = [] } = useQuery({
    queryKey: ["bank-accounts", "report-filter"],
    queryFn: () => listBankAccounts(),
  });
  return (
    <Select value={value || ALL} onValueChange={(next) => onChange(next === ALL ? "" : next)}>
      <SelectTrigger className="sm:w-48" aria-label="Account">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>All accounts</SelectItem>
        {accounts.map((account) => (
          <SelectItem key={account.id} value={String(account.id)}>
            {account.account_name}
            {!account.is_active && " (Inactive)"}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function CategoryFilter({
  kind,
  value,
  onChange,
}: {
  kind: "expense" | "item";
  value: string;
  onChange: (value: string) => void;
}) {
  const { data } = useQuery({
    queryKey: [kind === "item" ? "item-categories" : "expense-categories", "report-filter"],
    queryFn: () =>
      kind === "item"
        ? listItemCategories({ page_size: 200 })
        : listExpenseCategories({ page_size: 200 }),
  });
  return (
    <Select value={value || ALL} onValueChange={(next) => onChange(next === ALL ? "" : next)}>
      <SelectTrigger className="sm:w-48" aria-label="Category">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>All categories</SelectItem>
        {(data?.results ?? []).map((category) => (
          <SelectItem key={category.id} value={String(category.id)}>
            {category.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
