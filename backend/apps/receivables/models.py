"""
Receivable/Payable module: an aging + outstanding-balance view derived
entirely from Sales Invoices, Purchase Bills, Payment In/Out and
Credit/Debit Notes at request time. See docs/RECEIVABLE_PAYABLE_MODULE.md.

Deliberately no models here — this module is a read-only report over
existing financial documents, never a second source of truth. No
migrations are needed for this app.
"""
