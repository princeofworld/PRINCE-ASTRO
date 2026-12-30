"""Deterministic Chaldean numerology arithmetic.

This module returns arithmetic results and rule metadata only. It does not
make personality, fate, or predictive claims.
"""
from datetime import date, datetime
import re
from typing import Any

CHALDEAN_LETTER_VALUES = {
    **dict.fromkeys("AIJQY", 1),
    **dict.fromkeys("BKR", 2),
    **dict.fromkeys("CGLS", 3),
    **dict.fromkeys("DMT", 4),
    **dict.fromkeys("EHNX", 5),
    **dict.fromkeys("UVW", 6),
    **dict.fromkeys("OZ", 7),
    **dict.fromkeys("FP", 8),
}
MASTER_NUMBERS = frozenset({11, 22, 33})


def _parse_birth_date(value: date | datetime | str) -> date:
    """Accept a date/datetime or strict YYYY-MM-DD string."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise TypeError("dob must be a date, datetime, or YYYY-MM-DD string")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("dob must be a valid YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise ValueError("dob must use the exact YYYY-MM-DD format")
    return parsed


def _reduce_number(value: int, master_rule: str) -> tuple[int, bool]:
    if master_rule not in {"preserve", "reduce"}:
        raise ValueError("master_rule must be 'preserve' or 'reduce'")
    current = value
    while current > 9:
        if master_rule == "preserve" and current in MASTER_NUMBERS:
            return current, True
        current = sum(int(digit) for digit in str(current))
    return current, False


def calculate_chaldean(
    dob: date | datetime | str,
    full_name: str,
    *,
    master_rule: str = "preserve",
) -> dict[str, Any]:
    """Calculate Moolank, Bhagyank and Chaldean English Namank.

    master_rule applies consistently: preserve 11/22/33 when requested,
    otherwise reduce them to a single digit.
    """
    if master_rule not in {"preserve", "reduce"}:
        raise ValueError("master_rule must be 'preserve' or 'reduce'")
    if not isinstance(full_name, str):
        raise TypeError("full_name must be a string")

    birth_date = _parse_birth_date(dob)
    moolank_raw = birth_date.day
    moolank_value, moolank_master = _reduce_number(moolank_raw, master_rule)

    dob_digits = birth_date.strftime("%Y%m%d")
    bhagyank_raw = sum(int(digit) for digit in dob_digits)
    bhagyank_value, bhagyank_master = _reduce_number(bhagyank_raw, master_rule)

    normalized_name = re.sub(r"[^A-Za-z]", "", full_name).upper()
    namank_letters = [
        {"letter": letter, "value": CHALDEAN_LETTER_VALUES[letter]}
        for letter in normalized_name
    ]
    namank_raw = sum(item["value"] for item in namank_letters)
    namank_value, namank_master = _reduce_number(namank_raw, master_rule)
    namank_single_digit, _ = _reduce_number(namank_raw, "reduce")

    return {
        "moolank": {
            "raw": moolank_raw,
            "value": moolank_value,
            "master_number": moolank_master,
        },
        "bhagyank": {
            "raw": bhagyank_raw,
            "value": bhagyank_value,
            "master_number": bhagyank_master,
            "digits": dob_digits,
        },
        "namank": {
            "raw": namank_raw,
            "value": namank_value,
            "reduced_value": namank_single_digit,
            "master_number": namank_master,
            "normalized_name": normalized_name,
            "letters": namank_letters,
        },
        "rules": {"method": "chaldean", "master_rule": master_rule},
    }
