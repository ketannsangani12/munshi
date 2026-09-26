# Development Plan

Planned implementation order for Munshi. Each step should land as its own focused piece of work
(backend app + frontend module together), building on the foundation described in
[ARCHITECTURE.md](ARCHITECTURE.md).

1. **Project foundation** — ✅ done. Monorepo structure, Django + DRF setup, PostgreSQL, JWT
   auth (`login`/`refresh`/`logout`/`me`), custom `User` model, shared error envelope, React +
   Vite + Tailwind + shadcn-style UI shell, routing, protected routes, centralized Axios client,
   sidebar/header/placeholder pages, documentation.
2. **Parties** — ✅ done. Customers and suppliers. Core master data every later module depends
   on (a sales invoice needs a customer party; a purchase bill needs a supplier party).
3. **Items** — ✅ done. Products, services and materials (sarees, chundadi, les patti, thread,
   etc.), with categories and units. Core master data needed before invoices/bills can reference
   line items. See [ITEMS_MODULE.md](ITEMS_MODULE.md).
4. **Sales Invoices** — raise invoices against a party, using items from the Items master.
5. **Purchase Bills** — record bills received from supplier parties.
6. **Payment In** — record payments received from customers, applied against outstanding
   invoices.
7. **Payment Out** — record payments made to suppliers, applied against outstanding bills.
8. **Expenses** — day-to-day business expenses that aren't tied to a purchase bill.
9. **Credit Notes** — adjustments reducing what a customer owes (returns, discounts after the
   fact).
10. **Debit Notes** — adjustments reducing what's owed to a supplier.
11. **Inventory** — ✅ done. Simple, transaction-based stock levels derived from sales/purchase
    entries (no production/manufacturing tracking). See [INVENTORY_MODULE.md](INVENTORY_MODULE.md).
11a. **Party Ledger** — ✅ done. A derived, read-only chronological view over a party's
    transactions. See [PARTY_LEDGER_MODULE.md](PARTY_LEDGER_MODULE.md).
11b. **Receivable / Payable** — ✅ done. Outstanding-balance + aging view over open Sales
    Invoices/Purchase Bills. See [RECEIVABLE_PAYABLE_MODULE.md](RECEIVABLE_PAYABLE_MODULE.md).
12. **Reports** — other business summaries (sales/purchase/tax reports, ...) not already covered
    by the Party Ledger or Receivable/Payable module above.
13. **Dashboard improvements** — replace the placeholder with real summaries (sales this month,
    outstanding totals, recent activity) once Sales/Purchases/Payments exist.
14. **GST/tax features** — added later, once the core transaction flow is stable and it's clear
    exactly where tax needs to be captured and reported.

## Ground rules for every step

- Follow the "adding a new business module" checklists in
  [ARCHITECTURE.md](ARCHITECTURE.md#23-adding-a-new-business-module-backend) for both backend
  and frontend.
- A module isn't "done" until: migrations are committed, `python manage.py check` and the test
  suite pass, `npm run build` and `npm run lint` pass, and the placeholder page for that route has
  been replaced with real functionality.
- Don't jump ahead in this list — later modules assume earlier ones exist (e.g. Payment In
  assumes Sales Invoices and Parties already exist).
- Business modules are added incrementally; this document is a living plan and should be updated
  as priorities shift.
