"""
Bank/Cash report — one row per account, each from
``apps.banking.services.get_account_summary``: the same function behind the
Bank Ledger's summary cards and ``get_account_balance``. So every closing
balance here equals the account's Bank Ledger closing balance for the same
period by construction; there is no second balance calculation.

Inactive accounts are included: a deactivated account can still hold a
balance, and leaving it out would understate the total. Account numbers
appear masked only.
"""

from __future__ import annotations

from typing import Any

from ..definitions import ReportData
from ..params import ReportParams
from .common import ZERO


def account_type_choices() -> tuple[tuple[str, str], ...]:
    from apps.banking.models import BankAccount

    return tuple(BankAccount.AccountType.choices)


def build_bank_cash_report(company, params: ReportParams) -> ReportData:
    from apps.banking.models import BankAccount
    from apps.banking.services import get_account_summary

    accounts = BankAccount.objects.filter(company=company).order_by(
        "account_type", "account_name", "id"
    )
    if params.bank_account:
        accounts = accounts.filter(pk=params.bank_account.pk)
    if params.account_type:
        accounts = accounts.filter(account_type=params.account_type)

    to_date = params.to_date or params.as_of_date
    rows: list[dict[str, Any]] = []
    for account in accounts:
        summary = get_account_summary(account, from_date=params.from_date, to_date=to_date)
        rows.append(
            {
                "id": account.id,
                "account_name": account.account_name,
                "account_type": account.account_type,
                "account_type_label": account.get_account_type_display(),
                "bank_name": account.bank_name,
                "masked_account_number": account.masked_account_number,
                "is_active": account.is_active,
                "opening_balance": summary["opening_balance"],
                "money_in": summary["total_money_in"],
                "money_out": summary["total_money_out"],
                "closing_balance": summary["closing_balance"],
            }
        )

    def total(key: str, account_type: str | None = None) -> Any:
        return sum((row[key] for row in rows if account_type in (None, row["account_type"])), ZERO)

    summary = {
        "account_count": len(rows),
        "bank_balance": total("closing_balance", BankAccount.AccountType.BANK),
        "cash_balance": total("closing_balance", BankAccount.AccountType.CASH),
        "total_balance": total("closing_balance"),
        "opening_balance": total("opening_balance"),
        "total_money_in": total("money_in"),
        "total_money_out": total("money_out"),
    }
    return ReportData(rows=rows, summary=summary)
