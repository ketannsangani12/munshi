"""
Payment In / Payment Out business logic, kept out of views/serializers.

This module is the single source of truth for:

- Payment numbering (``generate_payment_number``/``generate_payment_out_number``)
  — the exact same race-safe, deletion-tolerant algorithm as
  ``apps.sales.services.generate_invoice_number``, just targeting
  ``PaymentIn``/``PaymentOut`` respectively.
- Allocation validation (``validate_allocations``/``validate_out_allocations``)
  — every rule from docs/PAYMENT_IN_MODULE.md / docs/PAYMENT_OUT_MODULE.md
  (party match, document status, outstanding amount, no double-allocating
  the same document, total vs. payment amount) in one place, so
  create/update/receive-or-pay can't drift apart.
- Lifecycle transitions for both directions (``create_payment_in``/
  ``create_payment_out``, ``update_payment_in``/``update_payment_out``,
  ``receive_payment_in``/``pay_payment_out``, ``cancel_payment_in``/
  ``cancel_payment_out``).

The Payment Out functions are deliberately a parallel, independent mirror
of the Payment In ones (not a shared/generalized implementation) — see
docs/PAYMENT_OUT_MODULE.md for why: ``validate_allocations`` is written
directly against ``SalesInvoice`` (its enum members, its ``party_id``/
``balance_amount``), so it isn't reusable as-is the way a pure function
like ``calculate_invoice_totals`` is; genuinely parameterizing it would
mean touching Payment In's existing, working code, which this module
avoids. This mirrors the same "independent copy, not cross-import" choice
``generate_payment_number`` itself already made relative to
``apps.sales.services.generate_invoice_number``.

Nothing here imports Django REST Framework — validation failures raise
``PaymentValidationError`` (a plain exception carrying a field-keyed error
dict, reused for both directions), which the serializer's ``create()``/
``update()`` catch and re-raise as ``serializers.ValidationError`` — the
same framework-agnostic pattern ``apps.sales.services.InvoiceCalculationError``
already established.

Money is always ``Decimal``; ``round_money`` is imported from
``apps.sales.services`` rather than redefined here (§14/§32 — "avoid
having multiple independent implementations of the same calculation").
Invoice/bill-side bookkeeping (``paid_amount``/``status``) is *also* never
duplicated here: every function that changes what an invoice owes calls
``apps.sales.services.recalculate_paid_amount``; every function that
changes what a bill owes calls
``apps.purchases.services.recalculate_paid_amount`` — each is the only
place that ever writes those two fields on its respective model.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from django.db import transaction

from apps.companies.models import Company
from apps.purchases.models import PurchaseBill
from apps.purchases.services import recalculate_paid_amount as recalculate_bill_paid_amount
from apps.sales.models import SalesInvoice
from apps.sales.services import recalculate_paid_amount, round_money

from .models import PaymentIn, PaymentInAllocation, PaymentOut, PaymentOutAllocation

PAYMENT_NUMBER_SEQUENCE_RE = re.compile(r"(\d+)\s*$")


class PaymentValidationError(Exception):
    """Raised for any invalid payment/allocation input. ``errors`` is a DRF-style field-keyed dict."""

    def __init__(self, errors: dict[str, list[str]]) -> None:
        self.errors = errors
        super().__init__(str(errors))


# ---------------------------------------------------------------------------
# Numbering
# ---------------------------------------------------------------------------


def generate_payment_number(company: Company) -> str:
    """
    Generate the next sequential Payment In number for ``company``, e.g.
    "PIN-0001". Identical algorithm to
    ``apps.sales.services.generate_invoice_number`` — locks the company's
    existing payment rows while computing the next sequence (so two
    concurrent payment creations can't collide), derived from the highest
    existing numeric suffix rather than a row count (so deleting a draft
    never causes a number to be reused). Never changes once assigned.
    """
    prefix = company.payment_in_prefix or "PIN-"
    with transaction.atomic():
        existing_numbers = list(
            PaymentIn.objects.select_for_update()
            .filter(company=company)
            .values_list("payment_number", flat=True)
        )
        max_sequence = 0
        for number in existing_numbers:
            match = PAYMENT_NUMBER_SEQUENCE_RE.search(number)
            if match:
                max_sequence = max(max_sequence, int(match.group(1)))
        return f"{prefix}{max_sequence + 1:04d}"


# ---------------------------------------------------------------------------
# Allocation validation
# ---------------------------------------------------------------------------


def validate_allocations(
    *,
    party,
    amount: Decimal,
    allocations: list[dict[str, Any]],
    lock: bool = False,
) -> list[dict[str, Any]]:
    """
    Validate a proposed set of allocations against every rule in
    docs/PAYMENT_IN_MODULE.md §Allocation rules:

    - Payment amount itself must be > 0.
    - Each allocated invoice must belong to the same party.
    - Each allocated invoice must not be DRAFT or CANCELLED.
    - Each allocation amount must be > 0 and must not exceed that
      invoice's *current* outstanding balance.
    - The same invoice can't be allocated twice in one payment.
    - The allocations' total must not exceed the payment amount.

    ``allocations`` is a list of ``{"invoice": SalesInvoice, "amount": Decimal}``.
    When ``lock=True`` (used at receive time, when the allocation is about
    to become real), each invoice is re-fetched with
    ``select_for_update()`` so its outstanding balance is checked against
    the freshest possible data and locked against concurrent payments —
    see docs/PAYMENT_IN_MODULE.md §Concurrency.

    Returns the validated list (with ``amount`` rounded to 2dp, and each
    invoice's row locked when ``lock=True``) or raises
    ``PaymentValidationError``.
    """
    if amount is None or amount <= 0:
        raise PaymentValidationError({"amount": ["Payment amount must be greater than zero."]})

    seen_invoice_ids: set[int] = set()
    total_allocated = Decimal("0.00")
    validated: list[dict[str, Any]] = []

    for index, entry in enumerate(allocations):
        invoice: SalesInvoice = entry["invoice"]
        alloc_amount = round_money(entry["amount"])

        if invoice.id in seen_invoice_ids:
            raise PaymentValidationError(
                {f"allocations.{index}.invoice": ["This invoice is allocated more than once."]}
            )
        seen_invoice_ids.add(invoice.id)

        if lock:
            invoice = SalesInvoice.objects.select_for_update().get(pk=invoice.pk)

        if invoice.party_id != party.id:
            raise PaymentValidationError(
                {
                    f"allocations.{index}.invoice": [
                        "This invoice does not belong to the selected party."
                    ]
                }
            )
        if invoice.status == SalesInvoice.Status.DRAFT:
            raise PaymentValidationError(
                {f"allocations.{index}.invoice": ["Cannot allocate a payment to a draft invoice."]}
            )
        if invoice.status == SalesInvoice.Status.CANCELLED:
            raise PaymentValidationError(
                {
                    f"allocations.{index}.invoice": [
                        "Cannot allocate a payment to a cancelled invoice."
                    ]
                }
            )
        if alloc_amount <= 0:
            raise PaymentValidationError(
                {f"allocations.{index}.amount": ["Allocation amount must be greater than zero."]}
            )

        outstanding = invoice.balance_amount
        if alloc_amount > outstanding:
            raise PaymentValidationError(
                {
                    f"allocations.{index}.amount": [
                        "Allocation cannot exceed the invoice outstanding amount."
                    ]
                }
            )

        total_allocated += alloc_amount
        validated.append({"invoice": invoice, "amount": alloc_amount})

    if total_allocated > amount:
        raise PaymentValidationError(
            {"allocations": ["Total allocation cannot exceed the payment amount."]}
        )

    return validated


def _replace_allocations(payment: PaymentIn, allocations: list[dict[str, Any]]) -> None:
    """Wholesale-replace a DRAFT payment's allocation rows — mirrors apply_calculated_items."""
    payment.allocations.all().delete()
    PaymentInAllocation.objects.bulk_create(
        [
            PaymentInAllocation(payment=payment, invoice=entry["invoice"], amount=entry["amount"])
            for entry in allocations
        ]
    )


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


def create_payment_in(
    *,
    company: Company,
    created_by,
    party,
    payment_date,
    amount: Decimal,
    payment_mode: str,
    bank_account=None,
    reference_number: str,
    notes: str,
    allocations: list[dict[str, Any]],
) -> PaymentIn:
    """
    Create a new DRAFT payment with its allocation rows. Draft allocations
    don't yet affect any invoice's paid_amount — that only happens once
    the payment is received (``receive_payment_in``) — but they're still
    validated now (§Allocation rules) so the user gets immediate feedback
    rather than discovering a problem only at receive time. ``bank_account``
    is validated by the serializer (apps.banking.services.validate_transaction_account)
    before this is ever called — never re-validated here.
    """
    validated = validate_allocations(party=party, amount=amount, allocations=allocations)

    with transaction.atomic():
        payment = PaymentIn.objects.create(
            company=company,
            payment_number=generate_payment_number(company),
            created_by=created_by,
            party=party,
            payment_date=payment_date,
            amount=round_money(amount),
            payment_mode=payment_mode,
            bank_account=bank_account,
            reference_number=reference_number,
            notes=notes,
            status=PaymentIn.Status.DRAFT,
        )
        _replace_allocations(payment, validated)
    return payment


def update_payment_in(
    payment: PaymentIn,
    *,
    party,
    payment_date,
    amount: Decimal,
    payment_mode: str,
    bank_account=None,
    reference_number: str,
    notes: str,
    allocations: list[dict[str, Any]],
) -> PaymentIn:
    """
    Replace a DRAFT payment's fields and allocations. Callers must ensure
    ``payment.status == DRAFT`` first (the view enforces this — see
    ``PaymentInDetailView._require_draft`` — the same defense-in-depth
    pattern as Sales Invoice's own draft-only editing).
    """
    validated = validate_allocations(party=party, amount=amount, allocations=allocations)

    with transaction.atomic():
        payment.party = party
        payment.payment_date = payment_date
        payment.amount = round_money(amount)
        payment.payment_mode = payment_mode
        payment.bank_account = bank_account
        payment.reference_number = reference_number
        payment.notes = notes
        payment.save()
        _replace_allocations(payment, validated)
    return payment


def _validate_finalize_account(payment: PaymentIn | PaymentOut) -> None:
    from apps.banking import services as banking_services

    try:
        banking_services.validate_finalize_account(
            bank_account_id=payment.bank_account_id,
            company=payment.company,
            payment_mode=payment.payment_mode,
        )
    except banking_services.BankingValidationError as exc:
        raise PaymentValidationError(exc.errors) from exc


def receive_payment_in(payment: PaymentIn) -> PaymentIn:
    """
    DRAFT -> RECEIVED: the moment this payment becomes a real financial
    transaction. Re-validates every allocation against each invoice's
    *live, locked* outstanding balance (state may have shifted since the
    draft was created or last edited — e.g. another payment against the
    same invoice was received in the meantime), then recalculates every
    affected invoice's paid_amount/status via
    ``apps.sales.services.recalculate_paid_amount`` — never a separate
    copy of that logic.
    """
    if payment.status != PaymentIn.Status.DRAFT:
        raise PaymentValidationError({"non_field_errors": ["Only draft payments can be received."]})

    with transaction.atomic():
        _validate_finalize_account(payment)
        existing = [
            {"invoice": allocation.invoice, "amount": allocation.amount}
            for allocation in payment.allocations.select_related("invoice").all()
        ]
        validated = validate_allocations(
            party=payment.party, amount=payment.amount, allocations=existing, lock=True
        )
        _replace_allocations(payment, validated)

        payment.status = PaymentIn.Status.RECEIVED
        payment.save(update_fields=["status", "updated_at"])

        for entry in validated:
            recalculate_paid_amount(entry["invoice"])
    return payment


def cancel_payment_in(payment: PaymentIn) -> PaymentIn:
    """
    RECEIVED -> CANCELLED. Never physically deletes the payment (it's real
    financial history) or its allocation rows (kept for audit — see the
    ``PaymentIn.allocated_amount`` docstring); instead, every invoice this
    payment was allocated to gets its paid_amount/status recalculated,
    which naturally excludes this payment's allocations now that its
    status is no longer RECEIVED.
    """
    if payment.status != PaymentIn.Status.RECEIVED:
        raise PaymentValidationError(
            {"non_field_errors": ["Only received payments can be cancelled."]}
        )

    with transaction.atomic():
        affected_invoices = list(
            SalesInvoice.objects.filter(payment_allocations__payment=payment).distinct()
        )
        payment.status = PaymentIn.Status.CANCELLED
        payment.save(update_fields=["status", "updated_at"])

        for invoice in affected_invoices:
            recalculate_paid_amount(invoice)
    return payment


# ---------------------------------------------------------------------------
# Payment Out — parallel mirror of everything above, against PurchaseBill.
# See the module docstring for why this is an independent mirror rather
# than a generalized/shared implementation.
# ---------------------------------------------------------------------------


def generate_payment_out_number(company: Company) -> str:
    """
    Generate the next sequential Payment Out number for ``company``, e.g.
    "PO-0001". Identical algorithm to ``generate_payment_number`` above.
    """
    prefix = company.payment_out_prefix or "PO-"
    with transaction.atomic():
        existing_numbers = list(
            PaymentOut.objects.select_for_update()
            .filter(company=company)
            .values_list("payment_number", flat=True)
        )
        max_sequence = 0
        for number in existing_numbers:
            match = PAYMENT_NUMBER_SEQUENCE_RE.search(number)
            if match:
                max_sequence = max(max_sequence, int(match.group(1)))
        return f"{prefix}{max_sequence + 1:04d}"


def validate_out_allocations(
    *,
    party,
    amount: Decimal,
    allocations: list[dict[str, Any]],
    lock: bool = False,
) -> list[dict[str, Any]]:
    """
    Validate a proposed set of allocations against every rule in
    docs/PAYMENT_OUT_MODULE.md §Allocation rules — the mirror image of
    ``validate_allocations`` above, against ``PurchaseBill``:

    - Payment amount itself must be > 0.
    - Each allocated bill must belong to the same party (supplier).
    - Each allocated bill must not be DRAFT or CANCELLED.
    - Each allocation amount must be > 0 and must not exceed that bill's
      *current* outstanding balance.
    - The same bill can't be allocated twice in one payment.
    - The allocations' total must not exceed the payment amount.

    ``allocations`` is a list of ``{"purchase_bill": PurchaseBill, "amount": Decimal}``.
    When ``lock=True`` (used at pay time, when the allocation is about to
    become real), each bill is re-fetched with ``select_for_update()`` so
    its outstanding balance is checked against the freshest possible data
    and locked against concurrent payments.

    Returns the validated list (with ``amount`` rounded to 2dp, and each
    bill's row locked when ``lock=True``) or raises
    ``PaymentValidationError``.
    """
    if amount is None or amount <= 0:
        raise PaymentValidationError({"amount": ["Payment amount must be greater than zero."]})

    seen_bill_ids: set[int] = set()
    total_allocated = Decimal("0.00")
    validated: list[dict[str, Any]] = []

    for index, entry in enumerate(allocations):
        bill: PurchaseBill = entry["purchase_bill"]
        alloc_amount = round_money(entry["amount"])

        if bill.id in seen_bill_ids:
            raise PaymentValidationError(
                {
                    f"allocations.{index}.purchase_bill": [
                        "This purchase bill is allocated more than once."
                    ]
                }
            )
        seen_bill_ids.add(bill.id)

        if lock:
            bill = PurchaseBill.objects.select_for_update().get(pk=bill.pk)

        if bill.party_id != party.id:
            raise PaymentValidationError(
                {
                    f"allocations.{index}.purchase_bill": [
                        "This purchase bill does not belong to the selected party."
                    ]
                }
            )
        if bill.status == PurchaseBill.Status.DRAFT:
            raise PaymentValidationError(
                {
                    f"allocations.{index}.purchase_bill": [
                        "Cannot allocate a payment to a draft purchase bill."
                    ]
                }
            )
        if bill.status == PurchaseBill.Status.CANCELLED:
            raise PaymentValidationError(
                {
                    f"allocations.{index}.purchase_bill": [
                        "Cannot allocate a payment to a cancelled purchase bill."
                    ]
                }
            )
        if alloc_amount <= 0:
            raise PaymentValidationError(
                {f"allocations.{index}.amount": ["Allocation amount must be greater than zero."]}
            )

        outstanding = bill.balance_amount
        if alloc_amount > outstanding:
            raise PaymentValidationError(
                {
                    f"allocations.{index}.amount": [
                        "Allocation cannot exceed the purchase bill outstanding amount."
                    ]
                }
            )

        total_allocated += alloc_amount
        validated.append({"purchase_bill": bill, "amount": alloc_amount})

    if total_allocated > amount:
        raise PaymentValidationError(
            {"allocations": ["Total allocation cannot exceed the payment amount."]}
        )

    return validated


def _replace_out_allocations(payment: PaymentOut, allocations: list[dict[str, Any]]) -> None:
    """Wholesale-replace a DRAFT payment's allocation rows — mirrors _replace_allocations."""
    payment.allocations.all().delete()
    PaymentOutAllocation.objects.bulk_create(
        [
            PaymentOutAllocation(
                payment=payment, purchase_bill=entry["purchase_bill"], amount=entry["amount"]
            )
            for entry in allocations
        ]
    )


def create_payment_out(
    *,
    company: Company,
    created_by,
    party,
    payment_date,
    amount: Decimal,
    payment_mode: str,
    bank_account=None,
    reference_number: str,
    notes: str,
    allocations: list[dict[str, Any]],
) -> PaymentOut:
    """
    Create a new DRAFT payment with its allocation rows. Draft allocations
    don't yet affect any bill's paid_amount — that only happens once the
    payment is paid (``pay_payment_out``) — but they're still validated
    now (§Allocation rules) so the user gets immediate feedback rather
    than discovering a problem only at pay time. ``bank_account`` is
    validated by the serializer before this is ever called — never
    re-validated here (mirrors ``create_payment_in``).
    """
    validated = validate_out_allocations(party=party, amount=amount, allocations=allocations)

    with transaction.atomic():
        payment = PaymentOut.objects.create(
            company=company,
            payment_number=generate_payment_out_number(company),
            created_by=created_by,
            party=party,
            payment_date=payment_date,
            amount=round_money(amount),
            payment_mode=payment_mode,
            bank_account=bank_account,
            reference_number=reference_number,
            notes=notes,
            status=PaymentOut.Status.DRAFT,
        )
        _replace_out_allocations(payment, validated)
    return payment


def update_payment_out(
    payment: PaymentOut,
    *,
    party,
    payment_date,
    amount: Decimal,
    payment_mode: str,
    bank_account=None,
    reference_number: str,
    notes: str,
    allocations: list[dict[str, Any]],
) -> PaymentOut:
    """
    Replace a DRAFT payment's fields and allocations. Callers must ensure
    ``payment.status == DRAFT`` first (the view enforces this — see
    ``PaymentOutDetailView._require_draft`` — the same defense-in-depth
    pattern as Payment In's own draft-only editing).
    """
    validated = validate_out_allocations(party=party, amount=amount, allocations=allocations)

    with transaction.atomic():
        payment.party = party
        payment.payment_date = payment_date
        payment.amount = round_money(amount)
        payment.payment_mode = payment_mode
        payment.bank_account = bank_account
        payment.reference_number = reference_number
        payment.notes = notes
        payment.save()
        _replace_out_allocations(payment, validated)
    return payment


def pay_payment_out(payment: PaymentOut) -> PaymentOut:
    """
    DRAFT -> PAID: the moment this payment becomes a real financial
    transaction. Re-validates every allocation against each bill's *live,
    locked* outstanding balance (state may have shifted since the draft
    was created or last edited — e.g. another payment against the same
    bill was paid in the meantime), then recalculates every affected
    bill's paid_amount/status via
    ``apps.purchases.services.recalculate_paid_amount`` — never a separate
    copy of that logic. Mirrors ``receive_payment_in`` exactly.
    """
    if payment.status != PaymentOut.Status.DRAFT:
        raise PaymentValidationError({"non_field_errors": ["Only draft payments can be paid."]})

    with transaction.atomic():
        _validate_finalize_account(payment)
        existing = [
            {"purchase_bill": allocation.purchase_bill, "amount": allocation.amount}
            for allocation in payment.allocations.select_related("purchase_bill").all()
        ]
        validated = validate_out_allocations(
            party=payment.party, amount=payment.amount, allocations=existing, lock=True
        )
        _replace_out_allocations(payment, validated)

        payment.status = PaymentOut.Status.PAID
        payment.save(update_fields=["status", "updated_at"])

        for entry in validated:
            recalculate_bill_paid_amount(entry["purchase_bill"])
    return payment


def cancel_payment_out(payment: PaymentOut) -> PaymentOut:
    """
    PAID -> CANCELLED. Never physically deletes the payment (it's real
    financial history) or its allocation rows (kept for audit — see the
    ``PaymentOut.allocated_amount`` docstring); instead, every bill this
    payment was allocated to gets its paid_amount/status recalculated,
    which naturally excludes this payment's allocations now that its
    status is no longer PAID. Mirrors ``cancel_payment_in`` exactly.
    """
    if payment.status != PaymentOut.Status.PAID:
        raise PaymentValidationError({"non_field_errors": ["Only paid payments can be cancelled."]})

    with transaction.atomic():
        affected_bills = list(
            PurchaseBill.objects.filter(payment_allocations__payment=payment).distinct()
        )
        payment.status = PaymentOut.Status.CANCELLED
        payment.save(update_fields=["status", "updated_at"])

        for bill in affected_bills:
            recalculate_bill_paid_amount(bill)
    return payment
