"""
Fixtures for the report tests. Every document is created and finalized
through its own module's services (never by writing totals directly), so
the reports are tested against exactly the data the app produces.
"""

from datetime import date
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.banking.models import BankAccount
from apps.companies.models import Company
from apps.credit_notes import services as credit_note_services
from apps.credit_notes.models import CreditNote
from apps.debit_notes import services as debit_note_services
from apps.debit_notes.models import DebitNote
from apps.expenses import services as expense_services
from apps.expenses.models import Expense, ExpenseCategory
from apps.items.models import Item, ItemCategory, Unit
from apps.parties.models import Party
from apps.payments import services as payment_services
from apps.payments.models import PaymentIn, PaymentOut
from apps.purchases import services as purchase_services
from apps.purchases.models import PurchaseBill
from apps.sales import services as sales_services
from apps.sales.models import SalesInvoice
from apps.users.models import User

D = Decimal
APRIL = date(2026, 4, 1)


class ReportTestCase(TestCase):
    def setUp(self) -> None:
        self.company = Company.objects.create(name="Munshi Test Co")
        self.user = User.objects.create_user(
            email="owner@example.com", password="Str0ng-Passw0rd!", company=self.company
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.customer = Party.objects.create(
            company=self.company, name="ABC Traders", party_type=Party.PartyType.CUSTOMER
        )
        self.supplier = Party.objects.create(
            company=self.company, name="XYZ Textiles", party_type=Party.PartyType.SUPPLIER
        )
        self.unit = Unit.objects.get(company=self.company, name="Piece")
        self.item = self._item("Consulting", service=True)
        self.bank = self._account("HDFC Current", "0")

    # --- masters -----------------------------------------------------------

    def _item(self, name: str, *, service: bool = False, company=None, track=False) -> Item:
        company = company or self.company
        return Item.objects.create(
            company=company,
            name=name,
            item_type=Item.ItemType.SERVICE if service else Item.ItemType.PRODUCT,
            category=ItemCategory.objects.get(company=company, name="Other"),
            unit=Unit.objects.get(company=company, name="Piece"),
            sale_price=D("1"),
            track_inventory=track,
            minimum_stock_level=D("10"),
        )

    def _account(self, name: str, opening: str, *, cash: bool = False, company=None) -> BankAccount:
        company = company or self.company
        if cash:
            return BankAccount.objects.create(
                company=company,
                account_name=name,
                account_type=BankAccount.AccountType.CASH,
                opening_balance=D(opening),
            )
        return BankAccount.objects.create(
            company=company,
            account_name=name,
            account_type=BankAccount.AccountType.BANK,
            bank_name=name.split()[0],
            account_number="123456789012",
            ifsc_code="HDFC0000123",
            opening_balance=D(opening),
        )

    # --- documents ---------------------------------------------------------

    def _line(self, rate, *, unit_key: str, item=None, quantity="1", gst_rate="0") -> dict:
        item = item or self.item
        return {
            "item_id": item.id,
            "item_name": item.name,
            "item_code": item.item_code,
            "hsn_sac": item.hsn_sac,
            unit_key: "Piece",
            "description": "",
            "quantity": D(quantity),
            "rate": D(str(rate)),
            "discount_type": "PERCENTAGE",
            "discount_value": D("0"),
            "gst_rate": D(gst_rate),
        }

    def _invoice(
        self,
        amount="0",
        *,
        on=APRIL,
        due=None,
        party=None,
        lines=None,
        tax_mode=SalesInvoice.TaxMode.NO_TAX,
        discount=None,
        finalize=True,
        company=None,
    ) -> SalesInvoice:
        company = company or self.company
        invoice = SalesInvoice.objects.create(
            company=company,
            invoice_number=sales_services.generate_invoice_number(company),
            party=party or self.customer,
            invoice_date=on,
            due_date=due or on,
            tax_mode=tax_mode,
            discount_type="FIXED",
            discount_value=D(discount or "0"),
        )
        sales_services.apply_calculated_items(
            invoice, lines or [self._line(amount, unit_key="unit")]
        )
        if finalize:
            sales_services.finalize_invoice(invoice)
        invoice.refresh_from_db()
        return invoice

    def _bill(
        self,
        amount="0",
        *,
        on=APRIL,
        due=None,
        party=None,
        lines=None,
        tax_mode=PurchaseBill.TaxMode.NO_TAX,
        finalize=True,
        company=None,
    ) -> PurchaseBill:
        company = company or self.company
        bill = PurchaseBill.objects.create(
            company=company,
            bill_number=purchase_services.generate_bill_number(company),
            party=party or self.supplier,
            bill_date=on,
            due_date=due or on,
            tax_mode=tax_mode,
        )
        purchase_services.apply_calculated_items(
            bill, lines or [self._line(amount, unit_key="unit_name")]
        )
        if finalize:
            purchase_services.finalize_bill(bill)
        bill.refresh_from_db()
        return bill

    def _credit_note(self, invoice, amount="0", *, on=APRIL, lines=None, return_to_stock=False):
        credit_note = CreditNote.objects.create(
            company=invoice.company,
            credit_note_number=credit_note_services.generate_credit_note_number(invoice.company),
            credit_note_date=on,
            party=invoice.party,
            sales_invoice=invoice,
            reason=CreditNote.Reason.SALES_RETURN,
            tax_mode=invoice.tax_mode,
            return_to_stock=return_to_stock,
        )
        credit_note_services.apply_calculated_items(
            credit_note, lines or [self._line(amount, unit_key="unit_name")]
        )
        return credit_note_services.record_credit_note(credit_note)

    def _debit_note(self, bill, amount="0", *, on=APRIL, lines=None, return_to_supplier=False):
        debit_note = DebitNote.objects.create(
            company=bill.company,
            debit_note_number=debit_note_services.generate_debit_note_number(bill.company),
            debit_note_date=on,
            party=bill.party,
            purchase_bill=bill,
            reason=DebitNote.Reason.PURCHASE_RETURN,
            tax_mode=bill.tax_mode,
            return_to_supplier=return_to_supplier,
        )
        debit_note_services.apply_calculated_items(
            debit_note, lines or [self._line(amount, unit_key="unit_name")]
        )
        return debit_note_services.record_debit_note(debit_note)

    def _payment_in(
        self, amount, *, on=APRIL, allocations=(), account=None, party=None, receive=True
    ):
        account = account or self.bank
        payment = payment_services.create_payment_in(
            company=account.company,
            created_by=self.user,
            party=party or self.customer,
            payment_date=on,
            amount=D(amount),
            payment_mode=PaymentIn.PaymentMode.BANK,
            bank_account=account,
            reference_number="UTR123",
            notes="",
            allocations=[
                {"invoice": invoice, "amount": D(value)} for invoice, value in allocations
            ],
        )
        return payment_services.receive_payment_in(payment) if receive else payment

    def _payment_out(self, amount, *, on=APRIL, allocations=(), account=None, party=None, pay=True):
        account = account or self.bank
        payment = payment_services.create_payment_out(
            company=account.company,
            created_by=self.user,
            party=party or self.supplier,
            payment_date=on,
            amount=D(amount),
            payment_mode=PaymentOut.PaymentMode.BANK,
            bank_account=account,
            reference_number="",
            notes="",
            allocations=[
                {"purchase_bill": bill, "amount": D(value)} for bill, value in allocations
            ],
        )
        return payment_services.pay_payment_out(payment) if pay else payment

    def _expense(
        self, amount, *, on=APRIL, gst_rate=None, category="Rent", account=None, record=True
    ) -> Expense:
        account = account or self.bank
        expense = Expense(
            company=account.company,
            expense_number=expense_services.generate_expense_number(account.company),
            expense_date=on,
            category=ExpenseCategory.objects.get(company=account.company, name=category),
            payment_mode=Expense.PaymentMode.BANK,
            bank_account=account,
            amount=D(amount),
            created_by=self.user,
        )
        if gst_rate is not None:
            expense.gst_applicable = True
            expense.tax_mode = Expense.TaxMode.INTRA_STATE
            expense.gst_rate = D(gst_rate)
        expense.save()
        expense_services.apply_calculated_totals(expense)
        return expense_services.record_expense(expense) if record else expense

    # --- API ---------------------------------------------------------------

    def report(self, slug: str, **params) -> dict:
        response = self.client.get(f"/api/reports/{slug}/", params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.data
