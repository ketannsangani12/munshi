"""
The Dashboard's figures — one read-only snapshot for the current financial
year (1 April – 31 March), built from the same services and rules as the
reports so every number on it agrees with the matching report:

- Sales / purchases: effective invoices and bills (``effective_queryset``),
  their stored totals.
- Money in / out: RECEIVED Payment In; PAID Payment Out plus RECORDED
  expenses — the Day Book's cash movements.
- Receivable / payable: ``apps.receivables.services`` summaries as of today.
- Cash & bank: ``apps.banking.services.get_account_balance`` per account.
- Low stock: ``apps.inventory.services.stock_status_q`` on current stock.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.utils import timezone

from ..params import ReportParams
from .common import (
    EXPENSE,
    PAYMENT_IN,
    PAYMENT_OUT,
    PURCHASE_BILL,
    SALES_INVOICE,
    ZERO,
    effective_queryset,
    money_sum,
)

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def financial_year(today: date) -> tuple[date, date]:
    start_year = today.year if today.month >= 4 else today.year - 1
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


def _month_starts(start: date, today: date) -> list[date]:
    """Every month from the FY start up to and including the current month."""
    months, current = [], start
    while current <= today:
        months.append(current)
        current = date(current.year + (current.month // 12), current.month % 12 + 1, 1)
    return months


def _monthly(queryset, date_field: str, amount_field: str) -> dict[date, Decimal]:
    rows = (
        queryset.order_by()
        .annotate(month=TruncMonth(date_field))
        .values("month")
        .annotate(total=money_sum(amount_field))
    )
    return {row["month"]: row["total"] for row in rows}


def _in_range(queryset, date_field: str, start: date, end: date):
    return queryset.filter(**{f"{date_field}__gte": start, f"{date_field}__lte": end})


def build_dashboard(company) -> dict[str, Any]:
    from apps.banking.models import BankAccount
    from apps.banking.services import get_account_balance
    from apps.inventory import services as inventory
    from apps.items.models import Item
    from apps.receivables import services as receivables

    from .transactions import build_all_transactions

    today = timezone.localdate()
    fy_start, fy_end = financial_year(today)
    month_start = today.replace(day=1)
    previous_month_start = (
        date(today.year - 1, 12, 1) if today.month == 1 else date(today.year, today.month - 1, 1)
    )

    sales = _in_range(effective_queryset(SALES_INVOICE, company), "invoice_date", fy_start, fy_end)
    purchases = _in_range(effective_queryset(PURCHASE_BILL, company), "bill_date", fy_start, fy_end)
    money_in = _in_range(effective_queryset(PAYMENT_IN, company), "payment_date", fy_start, fy_end)
    payments_out = _in_range(
        effective_queryset(PAYMENT_OUT, company), "payment_date", fy_start, fy_end
    )
    expenses = _in_range(effective_queryset(EXPENSE, company), "expense_date", fy_start, fy_end)

    def total(queryset, field: str) -> Decimal:
        return queryset.aggregate(total=money_sum(field))["total"]

    def between(queryset, date_field: str, start: date, end: date, field: str) -> Decimal:
        return total(_in_range(queryset, date_field, start, end), field)

    last_month_end = date.fromordinal(month_start.toordinal() - 1)

    sales_by_month = _monthly(sales, "invoice_date", "grand_total")
    purchases_by_month = _monthly(purchases, "bill_date", "total_amount")
    in_by_month = _monthly(money_in, "payment_date", "amount")
    out_by_month = _monthly(payments_out, "payment_date", "amount")
    expense_by_month = _monthly(expenses, "expense_date", "total_amount")
    monthly = [
        {
            "month": month.isoformat(),
            "label": f"{MONTH_LABELS[month.month - 1]} {str(month.year)[2:]}",
            "sales": sales_by_month.get(month, ZERO),
            "purchases": purchases_by_month.get(month, ZERO),
            "money_in": in_by_month.get(month, ZERO),
            "money_out": out_by_month.get(month, ZERO) + expense_by_month.get(month, ZERO),
        }
        for month in _month_starts(fy_start, today)
    ]

    receivable = receivables.get_receivable_summary(company, as_of_date=today)
    payable = receivables.get_payable_summary(company, as_of_date=today)

    accounts = [
        {
            "id": account.id,
            "name": account.account_name,
            "account_type": account.account_type,
            "balance": get_account_balance(account),
        }
        for account in BankAccount.objects.filter(company=company).order_by(
            "account_type", "account_name"
        )
    ]

    top_customers = [
        {
            "party_id": row["party_id"],
            "name": row["party__name"],
            "sales": row["sales"],
            "invoices": row["invoices"],
        }
        for row in sales.order_by()
        .values("party_id", "party__name")
        .annotate(sales=money_sum("grand_total"), invoices=Count("id"))
        .order_by("-sales", "party__name")[:5]
    ]

    stock_items = Item.objects.filter(company=company, track_inventory=True, is_active=True)
    low_stock = [
        {
            "id": item.id,
            "name": item.name,
            "unit": item.unit.name,
            "current_stock": item.current_stock,
            "minimum_stock_level": item.minimum_stock_level,
            "status": inventory.stock_status(item.current_stock, item.minimum_stock_level),
        }
        for item in stock_items.filter(
            inventory.stock_status_q("LOW_STOCK") | inventory.stock_status_q("OUT_OF_STOCK")
        )
        .select_related("unit")
        .order_by("current_stock", "name")[:6]
    ]

    recent_data = build_all_transactions(company, ReportParams(ordering="-date"))
    recent = [recent_data.to_row(row) for row in recent_data.rows[:6]]

    return {
        "as_of": today,
        "financial_year": {
            "start": fy_start,
            "end": fy_end,
            "label": f"FY {fy_start.year}-{str(fy_end.year)[2:]}",
        },
        "kpis": {
            "sales_fy": total(sales, "grand_total"),
            "sales_this_month": between(sales, "invoice_date", month_start, today, "grand_total"),
            "sales_last_month": between(
                sales, "invoice_date", previous_month_start, last_month_end, "grand_total"
            ),
            "invoice_count_fy": sales.count(),
            "purchases_fy": total(purchases, "total_amount"),
            "purchases_this_month": between(
                purchases, "bill_date", month_start, today, "total_amount"
            ),
            "purchases_last_month": between(
                purchases, "bill_date", previous_month_start, last_month_end, "total_amount"
            ),
            "money_in_fy": total(money_in, "amount"),
            "money_out_fy": total(payments_out, "amount") + total(expenses, "total_amount"),
            "receivable": receivable["total_receivable"],
            "receivable_overdue": receivable["overdue"],
            "payable": payable["total_payable"],
            "payable_overdue": payable["overdue"],
            "cash_bank_balance": sum((account["balance"] for account in accounts), ZERO),
            "low_stock_count": stock_items.filter(
                inventory.stock_status_q("LOW_STOCK") | inventory.stock_status_q("OUT_OF_STOCK")
            ).count(),
        },
        "monthly": monthly,
        "receivable_aging": [
            {"key": "not_due", "label": "Not due", "amount": receivable["not_due"]},
            {"key": "due_today", "label": "Due today", "amount": receivable["due_today"]},
            {"key": "overdue_1_30", "label": "1–30 days", "amount": receivable["overdue_1_30"]},
            {"key": "overdue_31_60", "label": "31–60 days", "amount": receivable["overdue_31_60"]},
            {"key": "overdue_61_90", "label": "61–90 days", "amount": receivable["overdue_61_90"]},
            {
                "key": "overdue_91_180",
                "label": "91–180 days",
                "amount": receivable["overdue_91_180"],
            },
            {
                "key": "overdue_180_plus",
                "label": "180+ days",
                "amount": receivable["overdue_180_plus"],
            },
        ],
        "accounts": accounts,
        "top_customers": top_customers,
        "low_stock": low_stock,
        "recent_transactions": recent,
    }
