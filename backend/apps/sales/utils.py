"""
Indian-currency amount-to-words, for the invoice PDF/print footer
("Eleven Thousand Twenty Five Rupees Only"). Self-contained — no external
dependency — using the Indian digit-grouping system (thousand / lakh /
crore) rather than the Western thousand/million/billion grouping, since
this is an Indian GST invoice.
"""

from decimal import Decimal

_ONES = [
    "",
    "One",
    "Two",
    "Three",
    "Four",
    "Five",
    "Six",
    "Seven",
    "Eight",
    "Nine",
    "Ten",
    "Eleven",
    "Twelve",
    "Thirteen",
    "Fourteen",
    "Fifteen",
    "Sixteen",
    "Seventeen",
    "Eighteen",
    "Nineteen",
]
_TENS = [
    "",
    "",
    "Twenty",
    "Thirty",
    "Forty",
    "Fifty",
    "Sixty",
    "Seventy",
    "Eighty",
    "Ninety",
]


def _two_digits_in_words(value: int) -> str:
    if value < 20:
        return _ONES[value]
    tens, ones = divmod(value, 10)
    return f"{_TENS[tens]} {_ONES[ones]}".strip()


def _three_digits_in_words(value: int) -> str:
    hundreds, remainder = divmod(value, 100)
    if hundreds and remainder:
        return f"{_ONES[hundreds]} Hundred {_two_digits_in_words(remainder)}"
    if hundreds:
        return f"{_ONES[hundreds]} Hundred"
    return _two_digits_in_words(remainder)


def _integer_in_words(value: int) -> str:
    """Indian grouping: ones/tens/hundreds, then thousand, lakh, crore."""
    if value == 0:
        return "Zero"

    crore, value = divmod(value, 1_00_00_000)
    lakh, value = divmod(value, 1_00_000)
    thousand, value = divmod(value, 1_000)
    hundred = value

    parts = []
    if crore:
        parts.append(f"{_integer_in_words(crore)} Crore")
    if lakh:
        parts.append(f"{_two_digits_in_words(lakh)} Lakh")
    if thousand:
        parts.append(f"{_two_digits_in_words(thousand)} Thousand")
    if hundred:
        parts.append(_three_digits_in_words(hundred))
    return " ".join(parts).strip()


def amount_in_words(amount: Decimal) -> str:
    """
    e.g. ``amount_in_words(Decimal("11025.00"))`` ->
    "Eleven Thousand Twenty Five Rupees Only".
    Includes paise in words when the amount has a non-zero fractional part.
    """
    amount = Decimal(amount).copy_abs()
    rupees = int(amount)
    paise = int((amount - rupees) * 100)

    words = f"{_integer_in_words(rupees)} Rupees"
    if paise:
        words += f" and {_two_digits_in_words(paise)} Paise"
    return f"{words} Only"
