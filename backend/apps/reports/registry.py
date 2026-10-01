"""
The Reports Phase 1 catalogue: one ``ReportDefinition`` per report. The
API, PDF and CSV all read from these, and ``GET /api/reports/`` publishes
them so the frontend renders each report from its definition.

Not here on purpose: Profit & Loss, Bill Wise Profit, Trial Balance,
Balance Sheet — they need an accounting / inventory-valuation foundation
this app doesn't have yet.
"""

from __future__ import annotations

from .definitions import (
    DATE,
    INTEGER,
    MONEY,
    PERCENT,
    QUANTITY,
    STATUS,
    TEXT,
    Column,
    FilterSpec,
    ReportDefinition,
    SummaryField,
)
from .services.aging import (
    AGING_BUCKET_CHOICES,
    AGING_ORDERINGS,
    build_purchase_aging,
    build_sale_aging,
)
from .services.banking import account_type_choices, build_bank_cash_report
from .services.cash import (
    CASH_ORDERINGS,
    build_expense_report,
    build_payment_in_report,
    build_payment_out_report,
    payment_mode_choices,
)
from .services.common import TRANSACTION_TYPE_CHOICES
from .services.documents import (
    DOCUMENT_ORDERINGS,
    DOCUMENT_STATUS_CHOICES,
    build_purchase_report,
    build_sales_report,
)
from .services.stock import STOCK_ORDERINGS, build_stock_report, stock_status_choices
from .services.tax import TAX_SOURCE_CHOICES, build_tax_report
from .services.transactions import TRANSACTION_ORDERINGS, build_all_transactions, build_day_book

# --- Filters ------------------------------------------------------------------

FROM_DATE = FilterSpec("from_date", "From date")
TO_DATE = FilterSpec("to_date", "To date")
AS_OF_DATE = FilterSpec("as_of_date", "As of")
SEARCH = FilterSpec("search", "Search")
PARTY = FilterSpec("party", "Party", model="parties.Party")
CUSTOMER = FilterSpec("party", "Customer", model="parties.Party")
SUPPLIER = FilterSpec("party", "Supplier", model="parties.Party")
ITEM = FilterSpec("item", "Item", model="items.Item")
BANK_ACCOUNT = FilterSpec("bank_account", "Account", model="banking.BankAccount")
EXPENSE_CATEGORY = FilterSpec("category", "Category", model="expenses.ExpenseCategory")
ITEM_CATEGORY = FilterSpec("category", "Category", model="items.ItemCategory")
DOCUMENT_STATUS = FilterSpec("status", "Status", choices=DOCUMENT_STATUS_CHOICES)
TRANSACTION_TYPE = FilterSpec(
    "transaction_type", "Transaction type", choices=TRANSACTION_TYPE_CHOICES
)
TAX_SOURCE = FilterSpec("transaction_type", "Transaction type", choices=TAX_SOURCE_CHOICES)
PAYMENT_MODE = FilterSpec("payment_mode", "Payment mode", choices=payment_mode_choices())
ACCOUNT_TYPE = FilterSpec("account_type", "Account type", choices=account_type_choices())
STOCK_STATUS = FilterSpec("stock_status", "Stock status", choices=stock_status_choices())
AGING_BUCKET = FilterSpec("aging_bucket", "Aging bucket", choices=AGING_BUCKET_CHOICES)
GST_RATE = FilterSpec("gst_rate", "GST rate")

# --- Shared column groups -----------------------------------------------------


def _tax_columns() -> tuple[Column, ...]:
    return (
        Column("taxable_amount", "Taxable", MONEY),
        Column("cgst_amount", "CGST", MONEY),
        Column("sgst_amount", "SGST", MONEY),
        Column("igst_amount", "IGST", MONEY),
        Column("tax_amount", "Total Tax", MONEY),
    )


def _tax_summary() -> tuple[SummaryField, ...]:
    return (
        SummaryField("taxable_amount", "Taxable Amount"),
        SummaryField("cgst_amount", "CGST"),
        SummaryField("sgst_amount", "SGST"),
        SummaryField("igst_amount", "IGST"),
        SummaryField("tax_amount", "Total Tax"),
    )


_TAX_TOTALS = tuple(
    (key, key)
    for key in ("taxable_amount", "cgst_amount", "sgst_amount", "igst_amount", "tax_amount")
)


def _party(label: str) -> Column:
    return Column("party_name", label, TEXT, link_type="PARTY", link_id_key="party_id")


def _document_report(*, purchase: bool) -> ReportDefinition:
    noun, party_label, link = (
        ("Bill", "Supplier", "PURCHASE_BILL")
        if purchase
        else ("Invoice", "Customer", "SALES_INVOICE")
    )
    note = "Debit Notes" if purchase else "Credit Notes"
    gross = "Gross Purchase" if purchase else "Gross Sales"
    net = "Net Purchase" if purchase else "Net Sales"
    round_off = (Column("round_off", "Round Off", MONEY),) if purchase else ()
    return ReportDefinition(
        slug="purchases" if purchase else "sales",
        title="Purchase Report" if purchase else "Sales Report",
        description=(
            f"Finalized purchase bills with their stored totals and tax; {note.lower()} shown separately."
            if purchase
            else f"Finalized sales invoices with their stored totals and tax; {note.lower()} shown separately."
        ),
        columns=(
            Column("date", "Date", DATE),
            Column("number", f"{noun} No.", TEXT, link_type=link, link_id_key="id"),
            _party(party_label),
            Column("subtotal", "Subtotal", MONEY),
            Column("discount_amount", "Discount", MONEY),
            *_tax_columns(),
            *round_off,
            Column("total", "Total", MONEY),
            Column("status", "Status", STATUS),
        ),
        summary_fields=(
            SummaryField("document_count", "Purchase Bills" if purchase else "Invoices", INTEGER),
            SummaryField("subtotal", "Subtotal"),
            SummaryField("discount_amount", "Discount"),
            *_tax_summary(),
            *((SummaryField("round_off", "Round Off"),) if purchase else ()),
            SummaryField("gross_total", gross),
            SummaryField("note_total", note, tone="negative"),
            SummaryField("net_total", net, tone="positive"),
        ),
        filters=(
            FROM_DATE,
            TO_DATE,
            SUPPLIER if purchase else CUSTOMER,
            ITEM,
            DOCUMENT_STATUS,
            SEARCH,
        ),
        orderings=DOCUMENT_ORDERINGS,
        default_ordering="-date",
        totals=(
            ("subtotal", "subtotal"),
            ("discount_amount", "discount_amount"),
            *_TAX_TOTALS,
            *((("round_off", "round_off"),) if purchase else ()),
            ("total", "gross_total"),
        ),
        empty_message=(
            "No purchase records found for the selected filters."
            if purchase
            else "No sales found for the selected filters."
        ),
        party_type="SUPPLIER" if purchase else "CUSTOMER",
        build=build_purchase_report if purchase else build_sales_report,
    )


def _transactions_report(*, day_book: bool) -> ReportDefinition:
    return ReportDefinition(
        slug="day-book" if day_book else "all-transactions",
        title="Day Book" if day_book else "All Transactions",
        description=(
            "Every finalized transaction in date order — a transaction list, not a double-entry journal."
            if day_book
            else "One list of every finalized sale, purchase, payment, expense and note."
        ),
        columns=(
            Column("date", "Date", DATE),
            Column("transaction_type", "Type", STATUS),
            Column(
                "transaction_number",
                "Number",
                TEXT,
                link_type_key="transaction_type",
                link_id_key="transaction_id",
            ),
            _party("Party"),
            Column("description", "Description", TEXT),
            Column("amount", "Amount", MONEY),
            Column("money_in", "Money In", MONEY),
            Column("money_out", "Money Out", MONEY),
            Column("status", "Status", STATUS),
        ),
        summary_fields=(
            SummaryField("transaction_count", "Transactions", INTEGER),
            SummaryField("total_money_in", "Money In", tone="positive"),
            SummaryField("total_money_out", "Money Out", tone="negative"),
        ),
        filters=(FROM_DATE, TO_DATE, TRANSACTION_TYPE, PARTY, SEARCH),
        orderings=TRANSACTION_ORDERINGS,
        default_ordering="date" if day_book else "-date",
        totals=(("money_in", "total_money_in"), ("money_out", "total_money_out")),
        empty_message="No transactions found for the selected filters.",
        build=build_day_book if day_book else build_all_transactions,
    )


def _aging_report(*, payable: bool) -> ReportDefinition:
    noun, party_label = ("Bill", "Supplier") if payable else ("Invoice", "Customer")
    return ReportDefinition(
        slug="purchase-aging" if payable else "sale-aging",
        title="Purchase Aging" if payable else "Sale Aging",
        description=(
            "Outstanding supplier bills by age, from the Payables module."
            if payable
            else "Outstanding customer invoices by age, from the Receivables module."
        ),
        columns=(
            _party(party_label),
            Column(
                "number",
                f"{noun} No.",
                TEXT,
                link_type="PURCHASE_BILL" if payable else "SALES_INVOICE",
                link_id_key="id",
            ),
            Column("date", f"{noun} Date", DATE),
            Column("due_date", "Due Date", DATE),
            Column("total", f"{noun} Total", MONEY),
            Column("paid_amount", "Paid", MONEY),
            Column("note_amount", "Debit Notes" if payable else "Credit Notes", MONEY),
            Column("outstanding", "Outstanding", MONEY),
            Column("days_overdue", "Days Overdue", INTEGER),
            Column("aging_bucket", "Aging", STATUS),
        ),
        summary_fields=(
            SummaryField("total", "Total Payable" if payable else "Total Receivable"),
            SummaryField("not_due", "Not Due"),
            SummaryField("due_today", "Due Today"),
            SummaryField("overdue_1_30", "1–30 Days", tone="negative"),
            SummaryField("overdue_31_60", "31–60 Days", tone="negative"),
            SummaryField("overdue_61_90", "61–90 Days", tone="negative"),
            SummaryField("overdue_91_180", "91–180 Days", tone="negative"),
            SummaryField("overdue_180_plus", "180+ Days", tone="negative"),
        ),
        filters=(
            AS_OF_DATE,
            SUPPLIER if payable else CUSTOMER,
            AGING_BUCKET,
            FROM_DATE,
            TO_DATE,
            SEARCH,
        ),
        orderings=AGING_ORDERINGS,
        default_ordering="due_date",
        totals=(("outstanding", "total"),),
        empty_message=(
            "No outstanding supplier bills found."
            if payable
            else "No outstanding customer invoices found."
        ),
        party_type="SUPPLIER" if payable else "CUSTOMER",
        build=build_purchase_aging if payable else build_sale_aging,
    )


def _payment_report(*, outgoing: bool) -> ReportDefinition:
    return ReportDefinition(
        slug="payment-out" if outgoing else "payment-in",
        title="Payment Out Report" if outgoing else "Payment In Report",
        description=(
            "Payments made to suppliers — each payment counted once, however it was allocated."
            if outgoing
            else "Payments received from customers — each payment counted once, however it was allocated."
        ),
        columns=(
            Column("date", "Date", DATE),
            Column(
                "number",
                "Payment No.",
                TEXT,
                link_type="PAYMENT_OUT" if outgoing else "PAYMENT_IN",
                link_id_key="id",
            ),
            _party("Supplier" if outgoing else "Customer"),
            Column("payment_mode", "Mode", STATUS),
            Column(
                "bank_account_name",
                "Account",
                TEXT,
                link_type="BANK_ACCOUNT",
                link_id_key="bank_account_id",
            ),
            Column("amount", "Amount", MONEY),
            Column("allocated_amount", "Allocated", MONEY),
            Column("unallocated_amount", "Unallocated", MONEY),
            Column("reference_number", "Reference", TEXT),
            Column("status", "Status", STATUS),
        ),
        summary_fields=(
            SummaryField("payment_count", "Payments", INTEGER),
            SummaryField("total_amount", "Total Amount"),
            SummaryField("allocated_amount", "Allocated"),
            SummaryField("unallocated_amount", "Unallocated"),
        ),
        filters=(
            FROM_DATE,
            TO_DATE,
            SUPPLIER if outgoing else CUSTOMER,
            PAYMENT_MODE,
            BANK_ACCOUNT,
            SEARCH,
        ),
        orderings=CASH_ORDERINGS,
        default_ordering="-date",
        totals=(
            ("amount", "total_amount"),
            ("allocated_amount", "allocated_amount"),
            ("unallocated_amount", "unallocated_amount"),
        ),
        empty_message="No payments found for the selected filters.",
        party_type="SUPPLIER" if outgoing else "CUSTOMER",
        build=build_payment_out_report if outgoing else build_payment_in_report,
    )


EXPENSES = ReportDefinition(
    slug="expenses",
    title="Expense Report",
    description="Recorded expenses with their GST, and a breakdown by category.",
    columns=(
        Column("date", "Date", DATE),
        Column("number", "Expense No.", TEXT, link_type="EXPENSE", link_id_key="id"),
        Column("category_name", "Category", TEXT),
        _party("Party"),
        Column("description", "Description", TEXT),
        Column("payment_mode", "Mode", STATUS),
        Column(
            "bank_account_name",
            "Account",
            TEXT,
            link_type="BANK_ACCOUNT",
            link_id_key="bank_account_id",
        ),
        *_tax_columns(),
        Column("total_amount", "Total", MONEY),
        Column("status", "Status", STATUS),
    ),
    summary_fields=(
        SummaryField("expense_count", "Expenses", INTEGER),
        SummaryField("total_amount", "Total Expenses"),
        *_tax_summary(),
    ),
    filters=(FROM_DATE, TO_DATE, EXPENSE_CATEGORY, PARTY, PAYMENT_MODE, BANK_ACCOUNT, SEARCH),
    orderings=CASH_ORDERINGS,
    default_ordering="-date",
    totals=(*_TAX_TOTALS, ("total_amount", "total_amount")),
    empty_message="No expenses found for the selected filters.",
    build=build_expense_report,
)

BANK_CASH = ReportDefinition(
    slug="bank-cash",
    title="Bank/Cash Report",
    description="Opening, money in, money out and closing balance for every bank and cash account.",
    columns=(
        Column("account_name", "Account", TEXT, link_type="BANK_ACCOUNT", link_id_key="id"),
        Column("account_type", "Type", STATUS),
        Column("bank_name", "Bank", TEXT),
        Column("masked_account_number", "Account No.", TEXT),
        Column("opening_balance", "Opening Balance", MONEY),
        Column("money_in", "Money In", MONEY),
        Column("money_out", "Money Out", MONEY),
        Column("closing_balance", "Closing Balance", MONEY),
    ),
    summary_fields=(
        SummaryField("bank_balance", "Bank Balance"),
        SummaryField("cash_balance", "Cash Balance"),
        SummaryField("total_balance", "Total Balance", tone="positive"),
        SummaryField("account_count", "Accounts", INTEGER),
    ),
    filters=(FROM_DATE, TO_DATE, AS_OF_DATE, BANK_ACCOUNT, ACCOUNT_TYPE),
    totals=(
        ("opening_balance", "opening_balance"),
        ("money_in", "total_money_in"),
        ("money_out", "total_money_out"),
        ("closing_balance", "total_balance"),
    ),
    empty_message="No bank or cash accounts found.",
    build=build_bank_cash_report,
)

STOCK = ReportDefinition(
    slug="stock",
    title="Stock Report",
    description="Quantity movement per item for the period — quantities only, no valuation.",
    columns=(
        Column("item_name", "Item", TEXT, link_type="STOCK_ITEM", link_id_key="id"),
        Column("item_code", "Code", TEXT),
        Column("unit_name", "Unit", TEXT),
        Column("opening_quantity", "Opening", QUANTITY),
        Column("stock_in", "Stock In", QUANTITY),
        Column("stock_out", "Stock Out", QUANTITY),
        Column("closing_quantity", "Closing", QUANTITY),
        Column("minimum_stock_level", "Minimum", QUANTITY),
        Column("stock_status", "Status", STATUS),
    ),
    summary_fields=(
        SummaryField("item_count", "Items", INTEGER),
        SummaryField("in_stock_count", "In Stock", INTEGER, tone="positive"),
        SummaryField("low_stock_count", "Low Stock", INTEGER),
        SummaryField("out_of_stock_count", "Out of Stock", INTEGER, tone="negative"),
    ),
    filters=(FROM_DATE, TO_DATE, AS_OF_DATE, ITEM, ITEM_CATEGORY, STOCK_STATUS, SEARCH),
    orderings=STOCK_ORDERINGS,
    default_ordering="item",
    empty_message="No stock movements found for the selected period.",
    build=build_stock_report,
)

TAX = ReportDefinition(
    slug="tax",
    title="GST / Tax Summary",
    description="Stored GST on sales, purchases, notes and expenses, by source and by rate.",
    columns=(
        Column("transaction_type", "Source", STATUS),
        Column("gst_rate", "GST Rate (%)", PERCENT),
        Column("document_count", "Documents", INTEGER),
        *_tax_columns(),
    ),
    summary_fields=(
        SummaryField("sales_invoice_tax", "Sales GST"),
        SummaryField("credit_note_tax", "Credit Note GST", tone="negative"),
        SummaryField("purchase_bill_tax", "Purchase GST"),
        SummaryField("debit_note_tax", "Debit Note GST", tone="negative"),
        SummaryField("expense_tax", "Expense GST"),
    ),
    filters=(FROM_DATE, TO_DATE, TAX_SOURCE, PARTY, GST_RATE),
    empty_message="No taxable transactions found for the selected filters.",
    build=build_tax_report,
)

REPORTS: dict[str, ReportDefinition] = {
    definition.slug: definition
    for definition in (
        _document_report(purchase=False),
        _document_report(purchase=True),
        _transactions_report(day_book=True),
        _transactions_report(day_book=False),
        _aging_report(payable=False),
        _aging_report(payable=True),
        _payment_report(outgoing=False),
        _payment_report(outgoing=True),
        EXPENSES,
        BANK_CASH,
        STOCK,
        TAX,
    )
}
