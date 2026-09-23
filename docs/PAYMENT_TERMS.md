# Payment Terms

A reusable, company-scoped "pay within N days" rule (e.g. "Due in 30 Days") that Parties and
Sales Invoices both reference, instead of each module inventing its own due-date concept. This
document covers the Payment Terms module specifically; see [ARCHITECTURE.md](ARCHITECTURE.md) for
how it fits into the rest of the app (§2.6 tenant scoping, §2.7 historical-snapshot discipline)
and [SALES_INVOICE_MODULE.md](SALES_INVOICE_MODULE.md) for how the Sales Invoice module consumes
it.

Deliberately **not** implemented by this module: interest/late fees, payment reminders of any
kind, per-party credit-limit enforcement (that's `Party.credit_limit`, unrelated), and separate
Purchase-side payment terms (Purchase Bills don't exist yet — when they do, they should reuse this
same `PaymentTerm` model, not a parallel one).

## 1. The business rule

Every party owes money on a due date, computed as:

```
due_date = invoice_date + payment_term.days
```

- `days = 0` means "due on the invoice date itself" (immediate/cash terms).
- `days = 30` on an invoice dated 1 March means a due date of 31 March.
- `days = 60` on an invoice dated 1 March means a due date of 30 April.

A payment term also carries a **default** flag: each company has exactly one default term (see
§3), used for any party that hasn't been given its own override.

## 2. Model (`backend/apps/settings/models.py`)

### `PaymentTerm`

Company-scoped like every business model (`company = FK(Company, on_delete=PROTECT)`, never
accepted from the client).

| Field | Type | Notes |
| --- | --- | --- |
| `name` | CharField(100) | Unique per company (`payment_term_company_name_unique`). |
| `days` | IntegerField | `>= 0`, enforced by both a `CheckConstraint` and serializer validation. `0` = "Due on Invoice Date". |
| `description` | TextField, blank OK | |
| `is_default` | BooleanField | At most one `True` per company — enforced by a **partial unique index** (`UniqueConstraint(fields=["company"], condition=Q(is_default=True))`), a real database guarantee, not just application-level checking. |
| `is_active` | BooleanField, default `True` | Soft deactivation — see §7. |

`display_label` is a model property, not a stored field: `"Due on Invoice Date"` for `days == 0`,
`"Due in 1 Day"` for `days == 1`, otherwise `"Due in N Days"`. Every UI surface (the Settings
table, `PaymentTermSelect`) reads this instead of re-deriving the phrasing independently.

### Why `apps.settings` is its own app, and why it loads early

`PaymentTerm` isn't owned by Parties or Sales specifically — both modules reference it, and a
future Purchase Bills module will too. Rather than picking one owner and creating a cross-module
dependency, it lives in a small, app-agnostic `apps.settings` app (the natural home for
company-level configuration that isn't tied to one business domain).

`apps.settings` is placed in `LOCAL_APPS` (`backend/config/settings/base.py`) immediately after
`apps.users` and *before* `apps.parties`/`apps.items`/`apps.sales` — specifically so those later
apps can do a normal, top-level `from apps.settings.models import PaymentTerm` /
`from apps.settings import services` import instead of needing the local-import-inside-function
workaround this codebase otherwise uses for backward references (e.g.
`apps.sales.services.recalculate_paid_amount`'s local import of `apps.payments.models`). The
*reverse* direction — `apps.settings.services.payment_term_in_use()` needing to query
`Party`/`SalesInvoice`, both of which load after `apps.settings` — does use that local-import
pattern, for the same circular-import reason.

## 3. Default seeding

Every company gets four standard terms automatically, mirroring the Items module's
categories/units seeding pattern exactly:

- `apps.settings.signals.seed_default_payment_terms` — a `post_save` receiver on `Company`
  (connected from `SettingsConfig.ready()`), fires only when the company row is newly `created`.
- `apps.settings.services.ensure_default_payment_terms(company)` — the underlying, idempotent
  service function: does nothing if the company already has *any* payment terms (so it never
  overwrites a company's customizations), otherwise creates:

  | Name | Days | Default? |
  | --- | --- | --- |
  | Due in 1 Day | 1 | |
  | Due in 30 Days | 30 | ✓ |
  | Due in 60 Days | 60 | |
  | Due in 90 Days | 90 | |

- `python manage.py seed_default_payment_terms` — an idempotent backfill command for any company
  that predates this feature (mirrors `seed_default_item_data`).

## 4. Resolution (`apps.settings.services.resolve_payment_term`)

The **single, centralized** function every caller uses to answer "which payment term applies
here?" — never re-derived independently in a view, a serializer, or React:

```python
def resolve_payment_term(company: Company, party: Party | None = None) -> PaymentTerm | None:
    1. If `party` has its own *active* payment term, use it.
    2. Otherwise (no party override, or the override has since been deactivated — see §7),
       fall back to the company's active default term.
    3. If neither exists (a company with no payment terms configured at all — should not happen
       in practice given §3's seeding, but defensively handled), return None. Callers treat that
       as "due on the invoice date" rather than raising.
```

`apps.settings.services.calculate_due_date(invoice_date, days) -> date` is the one place
`invoice_date + timedelta(days=days)` is computed — pure date arithmetic, no Django/DB access, so
it's trivially unit-testable.

## 5. `Party.payment_term`

```python
payment_term = models.ForeignKey(
    "settings.PaymentTerm", null=True, blank=True, on_delete=models.PROTECT, related_name="parties"
)
```

`NULL` means **"use the company default"** — a party never silently copies the company default's
`days` value onto itself at save time. This distinction matters: if a party is left on `NULL` and
the company later changes its default term (or that term's `days`), the party's *effective* term
changes right along with it. If a party is given an explicit override, changing the company
default has no effect on that party.

`PartyDetailSerializer` exposes the resolved view read-only, so the UI can show the difference
clearly (per the Party detail page: "Payment Terms: 60 Days" vs. "Payment Terms: Company Default
(30 Days)"):

| Field | Meaning |
| --- | --- |
| `payment_term` | The party's own raw FK value (an id, or `null`). Writable. |
| `payment_term_name` / `payment_term_days` | The *resolved* term's name/days (via `resolve_payment_term`), regardless of whether it came from the party or the company default. |
| `uses_company_default` | `True` iff `payment_term is None`. |
| `resolved_payment_term_id` | The id of the term that would apply to a **new invoice** for this party right now — lets the Sales Invoice form preselect the correct `PaymentTermSelect` option without re-implementing the resolution logic in React (see `InvoiceForm.tsx`'s `handlePartyChange`). |

**Migration note** (`apps/parties/migrations/0003_...py`): this replaced a pre-existing
`Party.payment_terms_days` plain integer field (see §9). A hand-written `RunPython` step, inserted
between the `AddField` (new FK) and `RemoveField` (old integer) operations, preserved existing
data: any party with `payment_terms_days > 0` got a same-days `PaymentTerm` found-or-created for
its company and linked; `payment_terms_days == 0` became `payment_term = NULL` (company default) —
the same "no override" meaning the old default value effectively had.

## 6. `SalesInvoice.payment_term` and the snapshot fields

```python
due_date = models.DateField()  # unchanged field, now server-computed only — see below

payment_term = models.ForeignKey(
    "settings.PaymentTerm", null=True, blank=True, on_delete=models.PROTECT,
    related_name="sales_invoices",
)
payment_term_name = models.CharField(max_length=100, blank=True)
payment_term_days = models.PositiveIntegerField(null=True, blank=True)
```

**Why the snapshot exists.** `payment_term` is a live FK, but it is deliberately **never** read
directly for display — only `payment_term_name`/`payment_term_days` (and `due_date`, computed
from them at the moment of resolution) are shown anywhere in the UI. `payment_term_name`/
`payment_term_days` are frozen copies, exactly the same discipline `SalesInvoiceItem` already
applies to `Item` (see [ARCHITECTURE.md](ARCHITECTURE.md) §2.7).

**Worked example of why this matters:** an invoice is created on 1 March referencing "Due in 60
Days" (`days=60`) — it's stamped with `payment_term_days=60`, `payment_term_name="Due in 60
Days"`, `due_date=30 April`. If someone later edits that same `PaymentTerm` row to mean 45 days
instead (or the party's own term is swapped to something else entirely), the already-created
invoice must keep showing "Due in 60 Days" / 30 April — never silently reflow to a new due date.
Only a **new** invoice created after the edit would pick up the new 45-day meaning. The `payment_term` FK itself is kept (rather than dropped) purely so `apps.settings.services.payment_term_in_use()`
can still correctly report "this term is referenced by an invoice" for the deletion guard (§7) —
it is not used for display.

`apps.sales.services.stamp_payment_term(invoice, term)` is the **one place** `due_date` /
`payment_term` / `payment_term_name` / `payment_term_days` are ever set together:

```python
def stamp_payment_term(invoice: SalesInvoice, term: PaymentTerm | None) -> None:
    invoice.payment_term = term
    invoice.payment_term_name = term.name if term else ""
    invoice.payment_term_days = term.days if term else None
    invoice.due_date = calculate_due_date(invoice.invoice_date, term.days) if term else invoice.invoice_date
```

`due_date` is **never** a client-writable field on `SalesInvoiceCreateUpdateSerializer` — it's
computed purely server-side, the same "never trust a value posted directly from the client"
principle already applied to every other computed invoice field (totals, tax amounts).

### Resolution flow on create/update (`SalesInvoiceCreateUpdateSerializer`)

- **Create**: if the client supplies an explicit `payment_term` id (validated to belong to the
  company, active-or-already-in-use), it's used as-is. Otherwise, `resolve_payment_term(company,
  party)` resolves one automatically — the backend is always authoritative, whether or not the
  frontend sent a choice.
- **Update** (draft only — see §7): three cases, matching the spec's exact requirements —
  1. The client explicitly sends `payment_term` (including an explicit `null`, meaning
     "re-resolve") → use that (or re-resolve if `null`).
  2. `payment_term` isn't in the payload but `party` changed → re-resolve for the new party.
  3. Neither changed (e.g. only `invoice_date` changed) → **keep the same term**, but still call
     `stamp_payment_term()` so `due_date` is recalculated from the new `invoice_date` — this is
     how "draft invoices recalculate due date when invoice_date changes" is satisfied without
     silently swapping out the user's chosen term.

### Queryset scoping (IDOR guard, with an edit-safety nuance)

Both `PartyCreateUpdateSerializer` and `SalesInvoiceCreateUpdateSerializer` scope their writable
`payment_term` field to `PaymentTerm.objects.filter(company=company, is_active=True)` in
`__init__` — the same pattern used everywhere else in this codebase for writable FK fields
(`party`, `item`, `category`, `unit`, ...). The nuance: when editing an **existing** party/invoice,
the queryset also unions in whichever term is *already* assigned, even if it has since gone
inactive — otherwise resaving unrelated fields (e.g. just a phone number) would spuriously fail
validation just because a term went inactive in the meantime.

## 7. Deactivation and deletion

- **Deactivating a term in use** (`apps.settings.services.deactivate_payment_term`): allowed for
  any non-default term, at any time — even if parties or invoices already reference it. What
  changes: `resolve_payment_term()` (§4) stops returning it for *new* resolutions (a party
  override that's since gone inactive falls back to the company default; the term simply
  disappears from `PaymentTermSelect`'s active-choices list for *new* selections). What does
  **not** change: any invoice that already snapshotted it (§6) keeps displaying exactly what it
  always did, and any party still pointing at it keeps that as its raw FK value (§5) — the
  IDOR-guard union above ensures that party can still be edited.
- **The default term can never be deactivated directly** — a company must always have a usable
  default. Set a different term as default first (§8), then deactivate the old one.
- **Deleting a term**: rejected if it's the default, or if `payment_term_in_use(term)` — any
  `Party` or `SalesInvoice` referencing it — returns `True` (`apps.settings.services.
  delete_payment_term`). Deactivate instead.

## 8. Setting the default (`POST /api/settings/payment-terms/{id}/set-default/`)

`apps.settings.services.set_default_payment_term(term)`: rejects an inactive term, otherwise
atomically clears `is_default` on whichever term currently holds it and sets it on the new one, in
a single `transaction.atomic()` block — so the partial-unique-index constraint (§2) is never
violated mid-transaction, and a concurrent "set default" race can't leave a company with zero or
two defaults.

## 9. What was *not* duplicated

Per the explicit "inspect before duplicating" requirement, three pre-existing concepts were
evaluated and reused/replaced rather than left alongside a new parallel one:

- **`SalesInvoice.due_date`** — already existed, already the field shown everywhere in the UI.
  Kept as the same field; only its *write* semantics changed (§6).
- **`SalesInvoice.due_date` as a *stored, queryable* column** — kept (not replaced by a computed
  property) specifically because `apps.sales.views` filters/orders by it directly (OVERDUE
  filtering, the outstanding-invoices ordering) — a DB column is what makes those queries
  efficient. Snapshotting `payment_term_days` separately still lets the invoice show "why" a given
  due date was chosen, without making `due_date` itself derived at read time.
- **`Party.payment_terms_days`** — removed (§5's migration note) once `Party.payment_term` (FK)
  existed, rather than kept as a second, disagreeing source of truth.

## 10. REST API

All endpoints live under `/api/settings/`, require authentication + `HasCompany`, and are scoped
to the authenticated user's company exactly like Parties/Items.

```
GET    /api/settings/payment-terms/                   List (unpaginated — a small, fully-shown reference list)
POST   /api/settings/payment-terms/                   Create (never as the default; is_default is read-only)
GET    /api/settings/payment-terms/{id}/               Retrieve
PUT    /api/settings/payment-terms/{id}/               Replace
PATCH  /api/settings/payment-terms/{id}/               Partial update (e.g. deactivate)
DELETE /api/settings/payment-terms/{id}/               Delete (rejected if default or in use — §7)
POST   /api/settings/payment-terms/{id}/set-default/   Makes this term the company's sole default (§8)
```

List is **unpaginated** (`pagination_class = None`) — a company's payment terms are a small,
fully-shown reference list, the same reasoning as `SalesInvoiceOutstandingView`.

**Party API** (`apps/parties/`) exposes `payment_term` (writable, nullable) plus the read-only
`payment_term_name`/`payment_term_days`/`uses_company_default`/`resolved_payment_term_id` fields
described in §5.

**Sales Invoice API** (`apps/sales/`) exposes `payment_term` (writable, optional — see §6's
resolution flow) on create/update, and `payment_term`/`payment_term_name`/`payment_term_days` on
the detail/list read serializers (the list serializer only includes `payment_term_name`, keeping
the table lean — `due_date` remains the primary column).

## 11. Frontend

| File | Purpose |
| --- | --- |
| `src/types/paymentTerm.ts` | `PaymentTerm`, `PaymentTermPayload`. |
| `src/services/paymentTermService.ts` | CRUD + `setDefaultPaymentTerm`. `listPaymentTerms()` returns a plain array (unpaginated, matching §10). |
| `src/features/settings/PaymentTermSelect.tsx` | Reusable dropdown, shared by the Party form and the Sales Invoice form (and intended for a future Purchase Bill form). An `allowCompanyDefault` prop switches between the Party form's nullable "Use Company Default" mode and the Invoice form's required-selection mode — one component, not two. |
| `src/features/settings/payment-term-schema.ts`, `src/pages/PaymentTermsSettingsPage.tsx` | The Settings CRUD page (`/settings/payment-terms`): table (Name/Days/Default/Status/Actions), create/edit dialog, set-default/activate-deactivate/delete row actions. |

**Party form/detail** (`features/parties/PartyForm.tsx`, `pages/PartyDetailPage.tsx`): the old
"Payment Terms (Days)" number input is replaced by `<PaymentTermSelect allowCompanyDefault />`;
the detail page reads the resolved `payment_term_name`/`uses_company_default` fields (§5) to show
either `"<Term Name>"` or `"Company Default (<Term Name>)"`.

**Sales Invoice form** (`features/sales/InvoiceForm.tsx`): the Due Date field became a disabled,
read-only `DatePicker` with a `<PaymentTermSelect>` next to it. Due date is **mirrored
client-side purely for immediate UX** (`invoice_date` + the selected term's `days`, via
`date-fns`'s `addDays`/`parseISO`/`format` — never `new Date()`, which parses a date-only ISO
string as UTC and can shift by a day depending on the browser's local timezone) — the backend
(§6) remains the sole source of truth and recomputes it independently on save. Selecting a
customer (`handlePartyChange`) fetches that party's detail and preselects
`resolved_payment_term_id` (§5) — but only in response to the user's own selection, never on the
form's initial mount, so editing an existing draft invoice's already-chosen term is never silently
overwritten by this UX convenience.

**Sales Invoice detail page** (`pages/SalesInvoiceDetailPage.tsx`): shows the invoice's own
`payment_term_name` snapshot (§6) — it does **not** re-fetch the party's current term, by
construction (the field simply isn't re-derived; it's read straight off the invoice response).

**Sales Invoice list page**: deliberately does **not** add a Payment Terms column — the table
already has nine columns plus a sticky Actions column, and Due Date (already present) remains the
more important field for this view.

## 12. Explicitly deferred

- Purchase Bill payment terms — should reuse this same `PaymentTerm` model when that module is
  built, not a parallel `PurchasePaymentTerm`.
- Interest/late fees, payment reminders, any Payment Out changes — none of this module touches
  Payment In/Out; payment terms only ever affect `due_date` and the OVERDUE display overlay
  (`apps.sales.services.display_status`), never payment allocation logic.
