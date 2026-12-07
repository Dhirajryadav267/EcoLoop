"""Shared input checks for phone numbers, names and postal codes.

Mirrored in frontend/src/utils/validation.ts so people see the same message
before submitting.
"""

from __future__ import annotations

import re

PHONE_HELP = "Enter a valid phone number: 10 digits (e.g. 98765 43210), or with a country code (e.g. +91 98765 43210)."
_PHONE_CHARS = re.compile(r"^\+?[0-9\s\-()]+$")


def phone_error(value: str) -> str | None:
    """None if ``value`` is a plausible phone number, else a message.

    Accepted: 10-digit Indian mobile (starts 6-9), 0 + 10 digits (STD landline),
    +91 followed by 10 digits, or another +country code with 8-15 digits in all.
    Spaces, dashes and brackets are allowed as separators.
    """
    v = value.strip()
    if not _PHONE_CHARS.match(v):
        return PHONE_HELP
    digits = re.sub(r"\D", "", v)
    if v.startswith("+"):
        if digits.startswith("91"):
            return None if re.fullmatch(r"91[1-9]\d{9}", digits) else "Indian numbers have 10 digits after +91."
        return None if 8 <= len(digits) <= 15 else PHONE_HELP
    if len(digits) == 10:
        return None if digits[0] in "6789" else "Mobile numbers start with 6, 7, 8 or 9 (add 0 or +91 for landlines)."
    if len(digits) == 11 and digits[0] == "0":
        return None
    return PHONE_HELP


def check_phone(value: str | None) -> str | None:
    if value is None or not value.strip():
        return value
    err = phone_error(value)
    if err:
        raise ValueError(err)
    return value.strip()


def check_person_name(value: str | None) -> str | None:
    """Names need a letter and can't contain digits."""
    if value is None:
        return value
    v = value.strip()
    if v and (not re.search(r"[^\W\d_]", v) or re.search(r"\d", v)):
        raise ValueError("Enter a name using letters (no digits).")
    return v


def check_postal_code(postal_code: str | None, country: str | None) -> str | None:
    if postal_code is None or not postal_code.strip():
        return postal_code
    pc = postal_code.strip()
    if (country or "").upper() == "IN":
        if not re.fullmatch(r"[1-9]\d{5}", pc):
            raise ValueError("Indian PIN codes have 6 digits and don't start with 0.")
    elif not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 \-]{1,9}", pc):
        raise ValueError("Enter a valid postal code.")
    return pc
