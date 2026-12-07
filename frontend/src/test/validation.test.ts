import { describe, expect, it } from "vitest";

import { cleanPhoneInput, nameError, numberError, phoneError, postalCodeError } from "@/utils/validation";

describe("validation", () => {
  it("accepts real phone numbers and rejects any number of digits", () => {
    for (const ok of ["98765 43210", "+91 98765 43210", "+91 20 5555 0101", "020-5555-0101", "+1 (415) 555-0100"]) expect(phoneError(ok)).toBeUndefined();
    for (const bad of ["12345", "98765432101234567", "5876543210", "+91 98765", "abc"]) expect(phoneError(bad)).toBeDefined();
    expect(phoneError("", true)).toBe("Enter a phone number.");
    expect(phoneError("")).toBeUndefined();
  });

  it("strips letters and caps length while typing", () => {
    expect(cleanPhoneInput("98a76+5")).toBe("98765");
    expect(cleanPhoneInput("+91 " + "9".repeat(40)).length).toBe(20);
  });

  it("checks names, PIN codes and number ranges", () => {
    expect(nameError("Asha Rao")).toBeUndefined();
    expect(nameError("12345")).toBeDefined();
    expect(nameError("A")).toBeDefined();
    expect(postalCodeError("411001", "IN")).toBeUndefined();
    expect(postalCodeError("4110", "IN")).toBeDefined();
    expect(postalCodeError("SW1A 1AA", "GB")).toBeUndefined();
    expect(numberError("5", { min: 1, max: 1000, integer: true })).toBeUndefined();
    expect(numberError("1001", { min: 1, max: 1000 })).toBe("Must be at most 1,000.");
    expect(numberError("1.5", { min: 1, max: 10, integer: true })).toBe("Enter a whole number.");
  });
});
