"""Password policy: length-based, following current NIST guidance (no forced
character classes), plus a block-list of the most common choices."""

from __future__ import annotations

MIN_LENGTH = 8
MAX_LENGTH = 128

_COMMON = {
    "password", "password1", "password123", "12345678", "123456789", "1234567890",
    "qwerty123", "qwertyuiop", "iloveyou", "11111111", "00000000", "abc12345",
    "admin123", "welcome1", "letmein1", "passw0rd", "ecoloop1", "ecoloop123",
}


def password_problem(password: str, email: str | None = None) -> str | None:
    """Return a user-facing reason the password is unacceptable, or None."""
    if len(password) < MIN_LENGTH:
        return f"Password must be at least {MIN_LENGTH} characters."
    if len(password) > MAX_LENGTH:
        return f"Password must be at most {MAX_LENGTH} characters."
    if password.lower() in _COMMON or len(set(password)) < 4:
        return "This password is too common. Please choose another."
    if email and password.lower() in (email.lower(), email.split("@")[0].lower()):
        return "Password must not be your email address."
    return None
