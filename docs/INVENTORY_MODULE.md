# Inventory Module

A **quantity-only stock ledger** — the authoritative source of "how much
stock does this item have, and why." A new, independent `apps.inventory`
app that integrates with the four existing document types (Purchase
Bills, Sales Invoices, Credit Notes, Debit Notes) plus a new Stock
Adjustment document, without rewriting any of them.

## 1. What Inventory is — and isn't

This is a **Basic Quantity Inventory System**, not a warehouse management
system. Deliberately **not** implemented:

- Multi-warehouse / location tracking, stock transfers between locations
- Batch/serial number tracking, barcodes
- Manufacturing/production (Bill of Materials), machine tracking
- Purchase Orders / Sales Orders (pre-transaction reservations)
- Inventory valuation — no FIFO/LIFO/weighted-average/COGS. Rate fields
  (`rate`, `opening_stock_rate`) are informational only; this module
  tracks quantity, never value.
- A general ledger or Party Ledger — see docs/ARCHITECTURE.md for what's
  still out of scope.

Every quantity change to a `track_inventory` Item is one row in
`StockMovement` — an append-only ledger, never updated or deleted once
created. `Item.current_stock` is a **cache** of that ledger's running
total, written exclusively by `apps.inventory.services`, never a
client-writable serializer field.

## 2. Models (`backend/apps/inventory/models.py`)

- **`StockMovement`** — one row per quantity change:
  - `movement_type` — OPENING_STOCK / PURCHASE / PURCHASE_REVERSAL /
    SALE / SALE_REVERSAL / CREDIT_NOTE / CREDIT_NOTE_REVERSAL /
    DEBIT_NOTE / DEBIT_NOTE_REVERSAL / ADJUSTMENT_IN / ADJUSTMENT_OUT /
    ADJUSTMENT_REVERSAL.
  - `quantity_change` — a single **signed** Decimal field (positive =
    stock in, negative = stock out), not a `quantity_in`/`quantity_out`
    pair — direction and magnitude are unambiguous from the sign alone,
    and every arithmetic consumer is a plain `Sum()`.
  - `reference_type`/`reference_id`/`reference_line_id` — plain
    `PositiveIntegerField`s (never `GenericForeignKey`, consistent with
    the rest of this codebase), pointing at the source document/line
    that caused this movement. `reference_line_id` is the basis of this
    module's idempotency guarantee (see §4).
  - `item_name`/`item_code`/`unit_name` — snapshotted from the *source
    document line* (or the Item, for OPENING_STOCK) at movement-creation
    time — same historical-snapshot discipline as every line-item model
    in this codebase. Editing the Item later never changes historical
    movement display.
- **`StockAdjustment`**/**`StockAdjustmentItem`** — the one *manual* way
  stock can change, for physical-count corrections. Mirrors every other
  multi-line document here (DRAFT → RECORDED → CANCELLED, snapshot item
  fields per line) but carries no GST/money calculation at all — pure
  quantities. `StockAdjustmentItem.adjustment_type` is ADJUSTMENT_IN or
  ADJUSTMENT_OUT.

`Item` (`apps.items.models`) gained four fields: `track_inventory`
(default `False` — inventory tracking is opt-in per item),
`opening_stock_date`, `minimum_stock_level` (drives the Low Stock
threshold), and `current_stock` (the cache described above).

## 3. Reversal, not deletion

Cancelling any document (Purchase Bill, Sales Invoice, Credit Note,
Debit Note, Stock Adjustment) never deletes or rewrites its original
stock movement(s). Instead it creates a **new** reversal movement
(`*_REVERSAL`), dated to the actual day of cancellation
(`timezone.localdate()`), not the original document's date — this is
the historically accurate answer to "what was stock as of a past date,"
which `get_stock_as_of()` can still answer correctly for any date before
the cancellation. Both the original and the reversal remain in the
ledger forever; they simply net to zero. `_reverse_movements_for_reference()`
is the one shared helper every `reverse_*` function uses.

## 4. Idempotency and concurrency — one lock, not two

`_create_movement()` is the sole function that ever writes a forward
`StockMovement` row. It:

1. Locks the **Item** row first (`Item.objects.select_for_update().get(...)`)
   — not a movement row, which might not exist yet and so can't be
   locked to prevent a race.
2. Inside that lock, checks whether a movement already exists for this
   exact `(reference_type, reference_line_id, movement_type)` triple
   (also enforced at the DB level by a partial unique constraint) — if
   so, this is a no-op. Calling "record this document's stock effect"
   twice (e.g. a retried request) never double-counts.
3. Still inside the same lock, validates against negative stock (unless
   `Company.allow_negative_stock` is on) and updates the cached
   `current_stock`.

Locking the Item row first means two concurrent attempts to move the
same item's stock fully serialize — verified by
`ConcurrencyTests(TransactionTestCase)`, which uses real
`threading.Thread` + a fresh DB connection per thread (not the default
single-connection `TestCase`) to genuinely exercise Postgres row
locking: exactly one of two concurrent stock-out attempts succeeds when
`allow_negative_stock=False`.

## 5. Opening stock — a deliberately different function

`set_opening_stock()` is not `_create_movement()` — opening stock is the
one movement that's legitimately editable after creation, under narrow
conditions:

- No opening movement yet, quantity > 0 → create it.
- No opening movement yet, quantity ≤ 0 → nothing to do.
- An opening movement already exists with the same quantity/date → no-op
  (re-saving an Item form untouched doesn't create a duplicate).
- An opening movement exists with a *different* quantity/date → safe to
  rewrite in place **only if no other movement exists yet for this
  item** — otherwise raises `InventoryError` telling the caller to use a
  Stock Adjustment instead, so historical stock is never silently
  corrupted once real activity has happened.

`apps.items.serializers.ItemCreateUpdateSerializer` calls this after
every save where `track_inventory` is on, translating `InventoryError`
into a normal `ValidationError`.

## 6. Integration points — extending, not rewriting

Four existing modules each gained exactly one local-import + try/except
block inside their existing lifecycle functions, always inside their
pre-existing `transaction.atomic()` block, always translating
`InventoryError` into that module's own established `*CalculationError`
type (so their view layers needed zero changes):

| Module | Forward | Reversal | Gated by |
|---|---|---|---|
| Purchase Bills | `finalize_bill()` → `record_purchase_bill_movements()` | `cancel_bill()` → `reverse_purchase_bill_movements()` | Always, for `track_inventory` lines |
| Sales Invoices | `finalize_invoice()` → `record_sales_invoice_movements()` | `cancel_invoice()` → `reverse_sales_invoice_movements()` | Always, for `track_inventory` lines |
| Credit Notes | `record_credit_note()` → `record_credit_note_movements()` | `cancel_credit_note()` → `reverse_credit_note_movements()` | `CreditNote.return_to_stock` (§7) |
| Debit Notes | `record_debit_note()` → `record_debit_note_movements()` | `cancel_debit_note()` → `reverse_debit_note_movements()` | `DebitNote.return_to_supplier` (§7) |

`apps.inventory.services` imports these four apps' models at module
level (safe: `LOCAL_APPS` in `config/settings/base.py` lists `inventory`
last, so it loads after all four). The reverse direction — those four
apps calling into `apps.inventory.services` — uses local (function-body)
imports, avoiding a circular import.

Every one of these functions also skips any line whose `item.track_inventory`
is `False` — Inventory only ever touches items that opted in.

## 7. Credit Note / Debit Note gating fields

A Credit Note or Debit Note does not always mean goods were physically
returned — only a *return*, not a price correction or billing
adjustment, should move stock. Two new `BooleanField(default=False)`
fields, checked explicitly rather than inferred from `reason`:

- `CreditNote.return_to_stock` — "Return items to stock" on the form.
- `DebitNote.return_to_supplier` — "Return items to supplier" on the
  form.

Inventory movements are created only when the flag is explicitly `True`.

## 8. Stock Adjustment lifecycle

```text
DRAFT -> RECORDED -> CANCELLED
```

Mirrors Credit Note/Debit Note's shape exactly (draft-only edit/delete,
`record_stock_adjustment()` creates one `ADJUSTMENT_IN` or
`ADJUSTMENT_OUT` movement per line, `cancel_stock_adjustment()` reverses
all of them via a single query on
`movement_type__in=[ADJUSTMENT_IN, ADJUSTMENT_OUT]`) but carries no
money at all. `adjustment_number` uses its own sequence
(`Company.stock_adjustment_prefix`, default `"SA-"`), independent of
every other document's numbering.

## 9. Negative stock

`Company.allow_negative_stock` (default `False`) gates whether
`_create_movement()` rejects a movement that would take
`current_stock` below zero. When `False` (the default), a Sale, Credit
Note return, or Adjustment Out that would overdraw stock raises
`InventoryError`, surfaced through whichever module initiated it as
that module's own `*CalculationError`.

## 10. Read-only API, and Stock Adjustments as their own document

`StockMovement` is never directly POST/PUT/PATCH/DELETE-able by a
client — the Inventory endpoints below are read-only; `StockMovementAdmin`
explicitly disables add/change/delete in the Django admin too. The only
way a user manually changes stock is a Stock Adjustment, which is
mounted at its own **top-level** URL (`/api/stock-adjustments/`,
separate from `/api/inventory/`) — the same precedent Expense Categories
set relative to Expenses.

```text
GET  /api/inventory/                          -> InventoryListView (search/category/stock_status filters)
GET  /api/inventory/{item_id}/                -> StockDetailView (summary cards)
GET  /api/inventory/{item_id}/movements/      -> StockMovementListView (paginated, running balance)

GET/POST             /api/stock-adjustments/
GET/PUT/PATCH/DELETE  /api/stock-adjustments/{id}/   (PUT/PATCH/DELETE: DRAFT only)
POST                  /api/stock-adjustments/{id}/record/
POST                  /api/stock-adjustments/{id}/cancel/
```

`StockMovementListView` annotates the running balance with a SQL window
function (`Window(expression=Sum("quantity_change"), order_by=[...])`)
rather than computing it in Python — this is correct under DRF
pagination, since window functions evaluate before `LIMIT`/`OFFSET`.

No granular permission system exists anywhere in this codebase (only
`HasCompany`); Inventory follows that same convention rather than
inventing `inventory.view`/`stock_adjustment.create` permissions.

## 11. Backfill and reconciliation

`python manage.py reconcile_inventory [--company ID]` is one idempotent,
non-destructive command doing two related things in a single pass:

- **Backfill** — for any pre-Inventory item with `track_inventory=True`
  and `opening_stock > 0` but no `OPENING_STOCK` movement yet, creates
  one (via `set_opening_stock`, so its own safety rules still apply).
- **Reconcile** — recomputes every tracked item's `current_stock` from
  the ledger via `recompute_current_stock()`, correcting any drift
  between the cache and the authoritative `StockMovement` sum.

Safe to run repeatedly; running it twice in a row is a no-op the second
time.

## 12. Frontend

- `types/inventory.ts`, `services/inventoryService.ts`,
  `services/stockAdjustmentService.ts`.
- `types/item.ts` extended: `track_inventory`/`current_stock`/
  `minimum_stock_level` on the list row, `opening_stock_date` on the
  detail shape, `track_inventory`/`opening_stock_date`/
  `minimum_stock_level` on the write payload (deliberately **not**
  `current_stock`, matching the backend's `ITEM_WRITABLE_FIELDS`).
- `features/items/ItemForm.tsx` gained an "Inventory" card: a Track
  Inventory checkbox (disabled and forced off for SERVICE items, same
  discipline as Opening Stock itself) plus, only while it's checked,
  Opening Stock Date and Minimum Stock Level fields.
- `features/inventory/` — `InventoryFilters.tsx`, `StockStatusBadge.tsx`,
  `StockAdjustmentFilters.tsx`, `StockAdjustmentStatusBadge.tsx`,
  `stock-adjustment-schema.ts`, `StockAdjustmentItemsTable.tsx`,
  `StockAdjustmentForm.tsx`.
- Pages: `InventoryPage` (overview list — search/category/stock-status
  filters, current vs. minimum stock, status badge), `StockDetailPage`
  (summary cards + movement history with running balance, movement-type
  and date-range filters), `StockAdjustmentsPage`, `StockAdjustmentNewPage`,
  `StockAdjustmentEditPage` (DRAFT-only, bounces to detail otherwise),
  `StockAdjustmentDetailPage`.
- Routes: `/inventory`, `/inventory/:itemId`, `/stock-adjustments`,
  `/stock-adjustments/new`, `/stock-adjustments/:id`,
  `/stock-adjustments/:id/edit`. Sidebar restructured: **Inventory** →
  Overview, Stock Adjustments (was a single link).
- `ItemDetailPage.tsx` gained an "Inventory" card (Track Inventory /
  Current Stock / Minimum Stock Level) and its former "Stock & Sales
  History" placeholder now links to the item's Stock Detail page when
  `track_inventory` is on.
- `CreditNoteForm.tsx` / `DebitNoteForm.tsx` each gained one checkbox
  ("Return items to stock" / "Return items to supplier") wired to §7's
  gating fields, with explanatory helper text so it's clear this only
  applies to physical returns.
- `ItemSelect` gained a `trackInventoryOnly` prop (used by the Stock
  Adjustment line-item table) backed by a new `track_inventory` query
  param on `GET /api/items/`.

## 13. Tests

- `apps/inventory/tests/test_inventory_services.py` — opening stock
  (create/no-op/safe-rewrite/reject-after-activity), the full
  purchase→sale→adjustment flow, Credit Note/Debit Note gating,
  negative-stock rejection (per module, asserting the exact exception
  type each raises), idempotent duplicate-call handling, cancellation
  net-effect (original + reversal nets to zero, both rows preserved),
  `get_stock_as_of()`/`recompute_current_stock()`, non-tracked items
  never generating movements.
- `apps/inventory/tests/test_inventory_api.py` — list/detail/movement
  history endpoints, Stock Adjustment CRUD + record/cancel, company
  isolation, and `ConcurrencyTests` (real threads, see §4).

## 14. Limitations

- No inventory valuation (FIFO/LIFO/weighted-average/COGS) — by design;
  see §1.
- No multi-warehouse, batch/serial, or barcode tracking — by design.
- No item-level reservation (Purchase/Sales Orders) — by design.
- `current_stock` is a cache, kept consistent incrementally; if it were
  ever to drift, `reconcile_inventory` (§11) is the authoritative fix,
  not a manual DB edit.
- No Reports integration — explicitly out of scope for this task,
  consistent with every other module in this codebase. Party Ledger
  (docs/PARTY_LEDGER_MODULE.md) and Receivable/Payable
  (docs/RECEIVABLE_PAYABLE_MODULE.md) are now built, but neither reads
  anything from this module — inventory movements have no financial
  effect, by design (see this doc's own §1).
