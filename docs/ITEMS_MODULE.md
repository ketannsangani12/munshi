# Items Module

Products, services, and materials the business buys and sells — sarees, chundadi, les patti,
thread, packing material, embroidery charges, and so on. This document covers the Items module
specifically; see [ARCHITECTURE.md](ARCHITECTURE.md) for how it fits into the rest of the app,
especially §2.6 (tenant scoping) and §2.7 (the historical-snapshot rule referenced below).

## 1. Models (`backend/apps/items/models.py`)

Three models, all company-scoped (`company = ForeignKey(Company, on_delete=PROTECT)`, never
accepted from the client — see ARCHITECTURE.md §2.6):

### `ItemCategory`

A simple grouping (e.g. "Saree", "Thread", "Packing"). Fields: `name`, `description`,
`is_active`, plus the usual `id`/`company`/`created_at`/`updated_at`. `(company, name)` is
unique — two companies can both have a "Saree" category, but one company can't have two.

### `Unit`

A unit of measure (e.g. "Piece" / `pcs`). Fields: `name`, `short_name`, `is_active`.
`(company, name)` is unique. **No conversion between units is implemented** (e.g. there is no "1
dozen = 12 pieces" logic) — that's an explicit future enhancement, not an oversight.

### `Item`

The product/service/material itself.

| Field                 | Type                    | Notes                                                                |
| ---------------------- | ------------------------ | --------------------------------------------------------------------- |
| `name`                 | CharField                | Required.                                                              |
| `item_code`            | CharField, blank OK      | Optional SKU. Unique within a company **when provided** (partial unique index — see §2 below). Manually entered; no auto-numbering. |
| `item_type`            | choices                  | `PRODUCT` / `SERVICE` / `MATERIAL` — see §3.                          |
| `category`             | FK → ItemCategory        | Required. Scoped to the item's own company.                          |
| `unit`                 | FK → Unit                | Required. Scoped to the item's own company.                          |
| `hsn_sac`              | CharField, blank OK      | Stored only — not validated against any government database.        |
| `gst_rate`              | Decimal(5,2), 0–100      | Default GST rate for future Sales/Purchase use. **No GST calculation logic lives here** (no CGST/SGST/IGST split, e-invoice, e-way bill, or HSN validation). |
| `sale_price`           | Decimal(12,2), ≥ 0       |                                                                        |
| `purchase_price`       | Decimal(12,2), ≥ 0       |                                                                        |
| `opening_stock`        | Decimal(12,3), ≥ 0       | See §4. Three decimal places (quantities like meters/kilograms can be fractional). |
| `opening_stock_rate`   | Decimal(12,2), ≥ 0       |                                                                        |
| `description`          | TextField, blank OK      |                                                                        |
| `is_active`            | BooleanField             | Soft deactivation — see §6.                                            |

All monetary and quantity fields are `DecimalField`, never `float`.

## 2. Item code

- Optional. When left blank, any number of items in the same company can have a blank code.
- When provided, unique **within a company** — enforced twice: a partial `UniqueConstraint`
  (`condition=Q(item_code__gt="")`) at the database level, and a friendly `ValidationError` in
  `ItemCreateUpdateSerializer.validate()` so a duplicate produces a clean 400, not a raw
  integrity error.
- Two different companies can both use `CHU-001` — it is never globally unique.
- No automatic SKU generation. The application has no generic numbering system to reuse yet; add
  one later if a real need appears rather than building it speculatively here.

## 3. Item types

`PRODUCT`, `SERVICE`, `MATERIAL` (Django `TextChoices`, uppercase values — matching the
convention already used for Party's `party_type`).

| Type       | Examples                                          |
| ----------- | -------------------------------------------------- |
| `PRODUCT`   | Saree, Chundadi, Les Patti                         |
| `MATERIAL`  | Thread, Packing Material, other raw materials      |
| `SERVICE`   | Embroidery Charges, Design Charges, other services |

## 4. Opening stock

`opening_stock` / `opening_stock_rate` capture the quantity and value a business already has on
hand when it starts using this software — e.g. Chundadi: 500 pieces @ ₹40, Saree: 100 @ ₹300.
These two fields alone are **not** a stock ledger — `opening_stock_rate` remains purely
informational (no valuation/COGS is ever computed from it). The Inventory module
(docs/INVENTORY_MODULE.md) is now built: when `track_inventory` is on, `opening_stock` (plus the
newer `opening_stock_date`) is converted into one `OPENING_STOCK` `StockMovement` via
`apps.inventory.services.set_opening_stock()`, and `Item.current_stock` — not `opening_stock` — is
the live, cached source of truth for stock on hand from then on. See §7.

## 5. Service items

Physical stock doesn't apply to services (e.g. "Embroidery Charges"). For `SERVICE` items:

- The **frontend** disables the Opening Stock / Opening Stock Rate fields and forces them to `0`
  the moment "Service" is selected (`features/items/ItemForm.tsx`).
- The **backend** is authoritative: `ItemCreateUpdateSerializer.validate()` rejects any
  `SERVICE` item with a non-zero `opening_stock`, or `track_inventory=True` on a `SERVICE` item,
  regardless of what the client sends.
- Every Inventory integration point (docs/INVENTORY_MODULE.md §6) skips any line whose
  `item.track_inventory` is `False`, so a `SERVICE` item — which can never have `track_inventory`
  on — never generates a stock movement.

## 6. Active / inactive

Same convention as Party: `is_active` is a soft flag, not a delete.

- Inactive items are hidden from `ItemSelect`'s default results (it always requests
  `is_active=true`) but remain fully visible/editable on the Items list under the "Inactive"
  filter and on their own detail page.
- Deactivating/reactivating is a `PATCH { is_active }`, confirmed via the same `ConfirmDialog`
  used everywhere else.
- Hard deletion (`DELETE /api/items/{id}/`) is only allowed when
  `apps.items.services.item_has_transactions()` returns `False` — always `True` today, since
  Sales/Purchase don't exist yet, but written as a single function so wiring in the real check
  later (once invoice/bill lines reference `Item`) automatically makes deletion safe everywhere
  that calls it. The same pattern protects `ItemCategory` and `Unit`: neither can be deleted
  while any item still references it (`category_in_use`/`unit_in_use`, backed by `on_delete
  =PROTECT` as a second line of defense).

## 7. Integration with later modules

This section originally documented planned future integration; Sales Invoices, Purchase Bills,
Credit/Debit Notes, and Inventory are now all built. Kept here as a pointer rather than deleted,
since the discipline it describes is still the rule those modules follow.

**Sales Invoices / Purchase Bills / Credit Notes / Debit Notes.** Each line item references `Item`
(and the document header references `Party`) by foreign key, but always copies a **snapshot** of
the values that mattered at that moment onto the line/header itself — `name`, `item_code`,
`hsn_sac`, `gst_rate`, `unit`, and the rate actually charged, from `Item`; name, GSTIN, billing
address, etc. from `Party`. Editing the master `Item` or `Party` later — a price change, a
renamed category, a corrected GST rate — never retroactively changes a historical document.
Neither `Item` nor `Party` has a "locked" or versioned field; the safeguard lives entirely in
each document's own line model, which stores its own copies rather than joining through to the
live master record at display time.

**Inventory (`StockMovement`).** See docs/INVENTORY_MODULE.md for the full write-up. In short:
`Item` gained `track_inventory`/`current_stock`/`minimum_stock_level`/`opening_stock_date`, and a
new `apps.inventory` app owns the append-only `StockMovement` ledger plus a `StockAdjustment`
document for manual corrections. `opening_stock`/`opening_stock_rate` on `Item` remain exactly as
described in §4 (the one-time snapshot fed into the ledger's opening movement); `current_stock`,
not either of those two fields, is the live source of truth for stock on hand once Inventory is
tracking an item.

## 8. Default categories and units

New companies shouldn't start with empty dropdowns. `apps.items.services
.ensure_default_categories_and_units(company)`:

- Creates 8 default categories: Saree, Chundadi, Les Patti, Raw Material, Thread, Packing,
  Services, Other.
- Creates 6 default units: Piece (pcs), Meter (m), Kilogram (kg), Gram (g), Dozen (dz), Box (box).
- Uses `get_or_create`, so it's **idempotent** — safe to call any number of times.

It's wired in two ways:

- **Automatically** for every new `Company`, via a `post_save` signal
  (`apps.items.signals.seed_default_categories_and_units`, connected from
  `ItemsConfig.ready()`).
- **On demand** via `python manage.py seed_default_item_data`, which backfills every existing
  company. Needed once for any company created *before* this module existed (this repo's
  "Default Company" was backfilled this way — see the command's own docstring).

## 9. REST API

All endpoints live under `/api/items/`, require authentication, and are scoped to the
authenticated user's company exactly like Parties (see ARCHITECTURE.md §2.6). Every list endpoint
uses the project's standard pagination (`?page=`, `?page_size=`, max 200) and the same
`{"error": {"code", "message", "details"}}` envelope for errors.

```
GET    /api/items/                     Search, filter, paginate
POST   /api/items/                     Create
GET    /api/items/{id}/                Retrieve
PUT    /api/items/{id}/                Replace
PATCH  /api/items/{id}/                Partial update (e.g. activate/deactivate)
DELETE /api/items/{id}/                Delete (rejected if the item has transactions)

GET    /api/items/categories/          List
POST   /api/items/categories/          Create
GET    /api/items/categories/{id}/     Retrieve
PUT    /api/items/categories/{id}/     Replace
PATCH  /api/items/categories/{id}/     Partial update
DELETE /api/items/categories/{id}/     Delete (rejected if any item uses it)

GET    /api/items/units/               List
POST   /api/items/units/               Create
GET    /api/items/units/{id}/          Retrieve
PUT    /api/items/units/{id}/          Replace
PATCH  /api/items/units/{id}/          Partial update
DELETE /api/items/units/{id}/          Delete (rejected if any item uses it)
```

**Items list query params:**

| Param        | Meaning                                                       |
| ------------- | --------------------------------------------------------------- |
| `search`      | Matches `name`, `item_code`, `hsn_sac` (case-insensitive contains). |
| `item_type`   | `PRODUCT` / `SERVICE` / `MATERIAL`.                              |
| `category`    | Category id. Non-numeric values are ignored, not a 500.        |
| `is_active`   | `true`/`false`. Omit to see both.                               |
| `ordering`    | `name`, `created_at`, `sale_price`, `purchase_price` (prefix `-` to reverse). |

The list view uses `select_related("category", "unit")` so the table's `category_name`/
`unit_name` columns never cause N+1 queries, regardless of how many items are returned.

**Response shape** (`ItemListSerializer` — `ItemDetailSerializer` adds `hsn_sac`,
`opening_stock`, `opening_stock_rate`, `description`, `created_at`, `updated_at`):

```json
{
  "id": 1,
  "name": "Chundadi",
  "item_code": "CHU-001",
  "item_type": "PRODUCT",
  "item_type_display": "Product",
  "category": 2,
  "category_name": "Chundadi",
  "unit": 1,
  "unit_name": "Piece",
  "sale_price": "50.00",
  "purchase_price": "40.00",
  "gst_rate": "5.00",
  "is_active": true
}
```

`category`/`unit` on create/update are re-scoped to the current company in
`ItemCreateUpdateSerializer.__init__` — an id belonging to another company is simply not a valid
choice, so attaching an item to another company's category/unit by guessing its id (IDOR) is
impossible; it fails validation the same way an unknown id would.

## 10. Validation

Frontend (Zod, `features/items/item-schema.ts`) mirrors these for immediate feedback; the
backend (model validators + `ItemCreateUpdateSerializer`) remains authoritative and is never
bypassed:

- Item name: required.
- Item type: required (one of the three choices).
- Category, Unit: required, and must belong to the current company.
- Sale price, Purchase price: ≥ 0 (zero allowed).
- Opening stock, Opening stock rate: ≥ 0.
- GST rate: 0–100 inclusive. Not mandatory (defaults to 0).
- Item code: not mandatory; unique per company when provided.
- Service items: opening stock must be 0 (§5).
- Category/Unit name: required; unique per company (same pattern as Item's name-scoped
  uniqueness, enforced in `validate_name` with a friendly message rather than a raw DB error).

## 11. Frontend

| Route              | Page                                    | Notes                                                    |
| -------------------- | ------------------------------------------ | ----------------------------------------------------------- |
| `/items`            | `pages/ItemsPage.tsx`                    | Table, search, filters (type/category/status), pagination, row actions (View/Edit/Deactivate). "Categories" and "Units" buttons open manager dialogs. |
| `/items/new`        | `pages/ItemNewPage.tsx`                  | `ItemForm` in create mode.                                 |
| `/items/{id}`       | `pages/ItemDetailPage.tsx`               | Sections: Basic Information, Pricing, Tax, Opening Stock, Inventory (current/minimum stock, added by docs/INVENTORY_MODULE.md), Additional Information, and "Stock & Sales History" (a link to the Stock Detail page when `track_inventory` is on, a placeholder otherwise). No tabs (unlike Party's detail page — nothing to tab between yet). |
| `/items/{id}/edit`  | `pages/ItemEditPage.tsx`                 | `ItemForm` in edit mode.                                    |

**Reusable components added by this module** (`src/features/items/`, `src/components/ui/`):

- `ItemForm.tsx` — the create/edit form (sections: Basic Information, Pricing, Tax, Inventory
  (Track Inventory / Opening Stock / Opening Stock Rate / Opening Stock Date / Minimum Stock
  Level — the latter two shown only while Track Inventory is on), Additional). Disables/zeroes
  Opening Stock and forces Track Inventory off for `SERVICE` items.
- `ItemFilters.tsx` — search + item type + category (dynamic, fetched) + status filters.
- `ItemTypeBadge.tsx` / `ItemStatusBadge.tsx`.
- `ItemSelect.tsx` — search-as-you-type picker (mirrors `PartySelect`), active items only by
  default, optional `filterType` and `trackInventoryOnly` (used by the Stock Adjustment line-item
  table, docs/INVENTORY_MODULE.md §12). Reused by Sales Invoices, Purchase Bills, Credit/Debit
  Notes, and Inventory rather than re-implementing a dropdown per module.
- `CategorySelect.tsx` / `UnitSelect.tsx` — plain dropdown pickers (not search-as-you-type —
  category/unit lists are small, so a `Select` populated from one query is the right amount of
  complexity). Loading and empty states included.
- `CategoryManagerDialog.tsx` / `UnitManagerDialog.tsx` — list + add/edit form + activate/
  deactivate + delete (with `ConfirmDialog`), opened from the Items page. Dialogs rather than
  dedicated pages/routes, since categories and units are lightweight reference data.
- New generic UI primitives this module needed and future modules can reuse:
  `components/ui/select.tsx`, `checkbox.tsx`, `tabs.tsx`, `popover.tsx`, `dialog.tsx`,
  `table.tsx`, `textarea.tsx`.

`src/services/itemService.ts`, `itemCategoryService.ts`, `unitService.ts` — one service module
per API resource, following the existing convention (never call Axios directly from a
component).
