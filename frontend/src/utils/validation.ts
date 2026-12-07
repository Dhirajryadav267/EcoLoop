// Shared form checks. Mirrors backend/app/schemas/validators.py so people
// see the same rule before submitting.

export const PHONE_HELP = "Enter a valid phone number: 10 digits (e.g. 98765 43210), or with a country code (e.g. +91 98765 43210).";
export const PHONE_MAX_LENGTH = 20;

/** Keeps only characters a phone number can contain, and caps the length. */
export function cleanPhoneInput(value: string): string {
  return value.replace(/[^0-9+\s\-()]/g, "").replace(/(?!^)\+/g, "").slice(0, PHONE_MAX_LENGTH);
}

/** undefined if valid. Empty is allowed unless `required`. */
export function phoneError(value: string, required = false): string | undefined {
  const v = value.trim();
  if (!v) return required ? "Enter a phone number." : undefined;
  if (!/^\+?[0-9\s\-()]+$/.test(v)) return PHONE_HELP;
  const digits = v.replace(/\D/g, "");
  if (v.startsWith("+")) {
    if (digits.startsWith("91")) return /^91[1-9]\d{9}$/.test(digits) ? undefined : "Indian numbers have 10 digits after +91.";
    return digits.length >= 8 && digits.length <= 15 ? undefined : PHONE_HELP;
  }
  if (digits.length === 10) return /^[6-9]/.test(digits) ? undefined : "Mobile numbers start with 6, 7, 8 or 9 (add 0 or +91 for landlines).";
  if (digits.length === 11 && digits.startsWith("0")) return undefined;
  return PHONE_HELP;
}

/** A person's name: 2–100 characters, with letters and no digits. */
export function nameError(value: string): string | undefined {
  const v = value.trim();
  if (!v) return "Enter your name.";
  if (v.length < 2) return "Enter your full name.";
  if (v.length > 100) return "Keep the name under 100 characters.";
  if (/\d/.test(v) || !/\p{L}/u.test(v)) return "Enter a name using letters (no digits).";
  return undefined;
}

/** Postal code: 6-digit PIN for India; otherwise 2–10 letters/digits. Optional. */
export function postalCodeError(value: string | null | undefined, country: string): string | undefined {
  const v = (value ?? "").trim();
  if (!v) return undefined;
  if (country.trim().toUpperCase() === "IN") return /^[1-9]\d{5}$/.test(v) ? undefined : "Indian PIN codes have 6 digits and don't start with 0.";
  return /^[A-Za-z0-9][A-Za-z0-9 -]{1,9}$/.test(v) ? undefined : "Enter a valid postal code.";
}

/** Number within [min, max]; `integer` for whole numbers. undefined if valid. */
export function numberError(value: string, { min, max, integer = false, minExclusive = false, label = "a number" }:
  { min: number; max: number; integer?: boolean; minExclusive?: boolean; label?: string }): string | undefined {
  const v = value.trim();
  if (!v) return `Enter ${label}.`;
  const n = Number(v);
  if (Number.isNaN(n)) return "Enter a number.";
  if (integer && !Number.isInteger(n)) return "Enter a whole number.";
  if (minExclusive ? n <= min : n < min) return minExclusive ? `Must be more than ${min}.` : `Must be at least ${min}.`;
  if (n > max) return `Must be at most ${max.toLocaleString()}.`;
  return undefined;
}
