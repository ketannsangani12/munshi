"""
Bank Account serializers.

``account_number`` is only ever accepted on **create** — it is not part of
``BankAccountCreateUpdateSerializer``'s writable fields on update (see
``validate``), matching the "safe fields to edit" list in the Banking Phase 1
spec (Account Name, Bank Name, IFSC, Branch, Notes, Active status — not
Account Type or Account Number). It is also never re-serialized back to the
client after creation — every read (list/detail) only ever exposes
``account_number_masked`` (see ``BankAccount.masked_account_number``), so
there is nothing for an edit form to prefill or accidentally round-trip.

``opening_balance``/``opening_balance_date`` are freely editable only until
the account has its first *effective* transaction (spec §48) — see
``apps.banking.services.account_has_effective_transactions``. This is the
same "protect financial history once it exists" posture as
``PaymentInCreateUpdateSerializer``'s DRAFT-only editing, just guarding two
specific fields instead of the whole record (a bank account, unlike a
payment, keeps being editable in its other fields for its whole life).

``company`` is deliberately never a serializer field — always injected
server-side from the authenticated user (see apps.banking.views), the same
convention as every other tenant-scoped model in this codebase.
"""

from typing import Any

from rest_framework import serializers

from . import services
from .models import BankAccount

WRITABLE_FIELDS = [
    "account_name",
    "account_type",
    "bank_name",
    "account_number",
    "ifsc_code",
    "branch_name",
    "opening_balance",
    "opening_balance_date",
    "notes",
    "is_active",
]

# Safe to edit at any time, per the Banking Phase 1 spec (§48) — everything
# else in WRITABLE_FIELDS is either create-only (account_type, account_number)
# or only editable before the account's first effective transaction
# (opening_balance, opening_balance_date).
ALWAYS_EDITABLE_FIELDS = {"account_name", "bank_name", "ifsc_code", "branch_name", "notes", "is_active"}
LOCKED_AFTER_CREATE_FIELDS = {"account_type", "account_number"}
LOCKED_AFTER_EFFECTIVE_TRANSACTION_FIELDS = {"opening_balance", "opening_balance_date"}


class BankAccountBriefSerializer(serializers.ModelSerializer):
    """
    Lean, read-only account summary embedded in Payment In/Payment Out/
    Expense responses (analogous to ``PaymentPartySerializer``/
    ``ExpenseCategorySummarySerializer``) — never the raw account number.
    """

    account_number_masked = serializers.CharField(source="masked_account_number", read_only=True)

    class Meta:
        model = BankAccount
        fields = ["id", "account_name", "account_type", "bank_name", "account_number_masked"]
        read_only_fields = fields


class BankAccountListSerializer(serializers.ModelSerializer):
    """Lean representation for the accounts table — never the raw account number (spec §27/§45)."""

    account_number_masked = serializers.CharField(source="masked_account_number", read_only=True)
    current_balance = serializers.SerializerMethodField()

    class Meta:
        model = BankAccount
        fields = [
            "id",
            "account_name",
            "account_type",
            "bank_name",
            "account_number_masked",
            "opening_balance",
            "current_balance",
            "is_active",
        ]
        read_only_fields = fields

    def get_current_balance(self, obj: BankAccount) -> str:
        return str(services.get_account_balance(obj))


class BankAccountDetailSerializer(serializers.ModelSerializer):
    """Full representation for the Account Detail page — masked account number (spec §29), never the raw one."""

    account_number_masked = serializers.CharField(source="masked_account_number", read_only=True)
    current_balance = serializers.SerializerMethodField()
    # Lets the Edit form know whether opening_balance/opening_balance_date
    # are still safe to change (spec §48) without re-deriving that guard
    # client-side — the serializer's own validate() remains authoritative.
    has_effective_transactions = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source="created_by.name", read_only=True, default="")

    class Meta:
        model = BankAccount
        fields = [
            "id",
            "account_name",
            "account_type",
            "bank_name",
            "account_number_masked",
            "ifsc_code",
            "branch_name",
            "opening_balance",
            "opening_balance_date",
            "current_balance",
            "has_effective_transactions",
            "is_active",
            "notes",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_current_balance(self, obj: BankAccount) -> str:
        return str(services.get_account_balance(obj))

    def get_has_effective_transactions(self, obj: BankAccount) -> bool:
        return services.account_has_effective_transactions(obj)


class BankAccountCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Validates create/update payloads. Response reuses
    ``BankAccountDetailSerializer`` so callers always get the full object
    back (masked account number included) rather than an echo of the raw
    input — same "reuse the detail serializer for to_representation"
    convention as Party/Payment In/Expense.
    """

    class Meta:
        model = BankAccount
        fields = WRITABLE_FIELDS

    def validate_account_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field is required.")

        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        queryset = BankAccount.objects.filter(company=company, account_name=value)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("An account with this name already exists.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        account_type = attrs.get("account_type", getattr(self.instance, "account_type", None))
        if account_type == BankAccount.AccountType.BANK:
            # A field is missing if it's blank in the merged view of
            # (incoming attrs, falling back to the existing instance value
            # on partial update) — spec §5: bank_name/account_number/
            # ifsc_code are required for BANK, not required for CASH.
            missing = []
            for field in ("bank_name", "account_number", "ifsc_code"):
                value = attrs.get(field, getattr(self.instance, field, "") if self.instance else "")
                if not value:
                    missing.append(field)
            if missing:
                raise serializers.ValidationError(
                    {field: ["This field is required for a bank account."] for field in missing}
                )
        # CASH: bank-only fields simply aren't required — never force-cleared
        # here, so a CASH account created with stray bank fields (e.g. a
        # corrected account_type) doesn't lose input the serializer never
        # asked it to remove.

        if self.instance is not None:
            locked_after_create = LOCKED_AFTER_CREATE_FIELDS.intersection(attrs)
            for field in locked_after_create:
                if attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError(
                        {
                            field: [
                                "This field cannot be changed after the account is created. "
                                "Deactivate this account and create a new one instead."
                            ]
                        }
                    )

            locked_financial = LOCKED_AFTER_EFFECTIVE_TRANSACTION_FIELDS.intersection(attrs)
            changed_financial = [
                field for field in locked_financial if attrs[field] != getattr(self.instance, field)
            ]
            if changed_financial and services.account_has_effective_transactions(self.instance):
                raise serializers.ValidationError(
                    {
                        field: [
                            "This account already has effective transactions — its opening "
                            "balance can no longer be changed here."
                        ]
                        for field in changed_financial
                    }
                )

        return attrs

    def create(self, validated_data: dict[str, Any]) -> BankAccount:
        request = self.context["request"]
        return BankAccount.objects.create(
            company=request.user.company, created_by=request.user, **validated_data
        )

    def update(self, instance: BankAccount, validated_data: dict[str, Any]) -> BankAccount:
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance

    def to_representation(self, instance: BankAccount) -> dict:
        return BankAccountDetailSerializer(instance, context=self.context).data


# ---------------------------------------------------------------------------
# Account Detail transaction preview (spec §29/§30) — read-only, derived.
# ---------------------------------------------------------------------------


class BankAccountTransactionSerializer(serializers.Serializer):
    """
    One row of ``GET /api/banking/accounts/{id}/transactions/`` — a plain
    ``Serializer`` (not ``ModelSerializer``) since entries are normalized
    dicts built by ``apps.banking.services.get_account_transactions``, not a
    Django model (mirrors ``apps.parties.serializers.PartyLedgerEntrySerializer``).
    """

    id = serializers.CharField()
    entry_type = serializers.CharField()
    entry_type_display = serializers.CharField()
    # Bank Ledger spec's field names (§35) — same values as entry_type/
    # entry_type_display/reference_id, kept alongside so existing consumers
    # of this shape keep working.
    transaction_type = serializers.CharField(source="entry_type")
    transaction_type_label = serializers.CharField(source="entry_type_display")
    transaction_id = serializers.IntegerField(source="reference_id", allow_null=True)
    transaction_date = serializers.DateField(allow_null=True)
    transaction_number = serializers.CharField()
    description = serializers.CharField()
    party_name = serializers.CharField(allow_blank=True)
    payment_mode = serializers.CharField(allow_blank=True)
    money_in = serializers.DecimalField(max_digits=14, decimal_places=2)
    money_out = serializers.DecimalField(max_digits=14, decimal_places=2)
    balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    reference_type = serializers.CharField()
    reference_id = serializers.IntegerField(allow_null=True)


class BankAccountSummarySerializer(serializers.Serializer):
    """``GET /api/banking/accounts/{id}/summary/`` — the Account Detail page's summary cards (spec §29/§56)."""

    account = serializers.SerializerMethodField()
    from_date = serializers.SerializerMethodField()
    to_date = serializers.SerializerMethodField()
    opening_balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_money_in = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_money_out = serializers.DecimalField(max_digits=14, decimal_places=2)
    closing_balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    entry_count = serializers.IntegerField()

    def get_account(self, _obj: dict) -> dict:
        account: BankAccount = self.context["account"]
        return {
            "id": account.id,
            "account_name": account.account_name,
            "account_type": account.account_type,
        }

    def get_from_date(self, _obj: dict):
        return self.context.get("from_date")

    def get_to_date(self, _obj: dict):
        return self.context.get("to_date")
