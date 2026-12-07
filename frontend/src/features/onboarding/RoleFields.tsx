import { Check } from "lucide-react";
import type { ReactNode } from "react";
import { cleanPhoneInput, PHONE_MAX_LENGTH, phoneError } from "@/utils/validation";

import { Input, Label } from "@/components/ui/input";
import {
  EMPTY_LOCATION,
  LocationPicker,
  toLocation,
  validateLocation,
  type LocationDraft,
  type LocationErrors,
} from "@/features/onboarding/LocationPicker";
import type { LocationValue, Option, Organization, VolunteerDetails } from "@/types/auth";
import { cn } from "@/utils/cn";

// --- Small building blocks ------------------------------------------------------------
type Errors = Record<string, string | undefined>;

export function Field({
  id,
  label,
  error,
  hint,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {error ? (
        <p id={`${id}-error`} className="text-sm text-destructive">
          {error}
        </p>
      ) : hint ? (
        <p className="text-xs text-muted-foreground">{hint}</p>
      ) : null}
    </div>
  );
}

export function TextInput({
  id,
  label,
  value,
  onChange,
  error,
  hint,
  ...rest
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  error?: string;
  hint?: ReactNode;
} & Omit<React.InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "id">) {
  return (
    <Field id={id} label={label} error={error} hint={hint}>
      <Input
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        {...rest}
      />
    </Field>
  );
}

export function ChoiceChips({
  legend,
  options,
  selected,
  onChange,
  error,
  multiple = true,
}: {
  legend: string;
  options: Option[];
  selected: string[];
  onChange: (v: string[]) => void;
  error?: string;
  multiple?: boolean;
}) {
  const toggle = (value: string) => {
    if (!multiple) return onChange([value]);
    onChange(selected.includes(value) ? selected.filter((v) => v !== value) : [...selected, value]);
  };
  return (
    <fieldset>
      <legend className="mb-2 text-sm font-medium">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((o) => {
          const on = selected.includes(o.value);
          return (
            <label
              key={o.value}
              className={cn(
                "inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring",
                on ? "border-forest-700 bg-forest-700 text-white" : "bg-card hover:bg-muted",
              )}
            >
              <input
                type={multiple ? "checkbox" : "radio"}
                className="sr-only"
                checked={on}
                onChange={() => toggle(o.value)}
              />
              {on && <Check className="size-3.5" aria-hidden="true" />}
              {o.label}
            </label>
          );
        })}
      </div>
      {error && <p className="mt-1.5 text-sm text-destructive">{error}</p>}
    </fieldset>
  );
}

const positiveNumber = (v: string, label: string, { min = 0, integer = false } = {}) => {
  const n = Number(v);
  if (v.trim() === "" || Number.isNaN(n)) return `Enter the ${label}.`;
  if (integer && !Number.isInteger(n)) return `Enter a whole number.`;
  if (n < min || n <= 0) return `Must be at least ${Math.max(min, 1)}.`;
  return undefined;
};

// --- Organization (shared by NGO, recycler, food business) ------------------------------
export interface OrgDraft {
  name: string;
  registration_number: string;
  contact_phone: string;
  contact_email: string;
  website: string;
  description: string;
  sameLocation: boolean;
  location: LocationDraft;
}

export const emptyOrg = (): OrgDraft => ({
  name: "",
  registration_number: "",
  contact_phone: "",
  contact_email: "",
  website: "",
  description: "",
  sameLocation: true,
  location: { ...EMPTY_LOCATION },
});

export function orgDraftFrom(o: Organization): OrgDraft {
  return {
    name: o.name,
    registration_number: o.registration_number ?? "",
    contact_phone: o.contact_phone ?? "",
    contact_email: o.contact_email ?? "",
    website: o.website ?? "",
    description: o.description ?? "",
    sameLocation: false,
    location: { ...o.location },
  };
}

export function validateOrg(d: OrgDraft, { registrationRequired }: { registrationRequired: boolean }): Errors & { location?: LocationErrors } {
  const e: Errors & { location?: LocationErrors } = {};
  if (d.name.trim().length < 2) e.name = "Enter the organization's name.";
  if (registrationRequired && !d.registration_number.trim()) e.registration_number = "This is needed for verification.";
  const phoneErr = phoneError(d.contact_phone);
  if (phoneErr) e.contact_phone = phoneErr;
  if (d.contact_email && !/^\S+@\S+\.\S+$/.test(d.contact_email.trim())) e.contact_email = "Enter a valid email address.";
  if (!d.sameLocation) {
    const loc = validateLocation(d.location);
    if (Object.keys(loc).length) e.location = loc;
  }
  return e;
}

export function orgPayload(d: OrgDraft): Record<string, unknown> {
  const opt = (v: string) => v.trim() || null;
  return {
    name: d.name.trim(),
    registration_number: opt(d.registration_number),
    contact_phone: opt(d.contact_phone),
    contact_email: opt(d.contact_email),
    website: opt(d.website),
    description: opt(d.description),
    location: d.sameLocation ? null : toLocation(d.location),
  };
}

export function OrgFields({
  prefix,
  value,
  onChange,
  errors,
  registrationLabel,
  registrationHint,
  allowSameLocation = true,
}: {
  prefix: string;
  value: OrgDraft;
  onChange: (v: OrgDraft) => void;
  errors: Errors & { location?: LocationErrors };
  registrationLabel: string;
  registrationHint?: string;
  allowSameLocation?: boolean;
}) {
  const set = <K extends keyof OrgDraft>(k: K, v: OrgDraft[K]) => onChange({ ...value, [k]: v });
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <TextInput id={`${prefix}-name`} label="Organization name" value={value.name} onChange={(v) => set("name", v)} error={errors.name} />
        <TextInput
          id={`${prefix}-reg`}
          label={registrationLabel}
          value={value.registration_number}
          onChange={(v) => set("registration_number", v)}
          error={errors.registration_number}
          hint={registrationHint}
        />
        <TextInput id={`${prefix}-phone`} label="Contact phone (optional)" type="tel" inputMode="tel" maxLength={PHONE_MAX_LENGTH} placeholder="020 5555 0101" value={value.contact_phone} onChange={(v) => set("contact_phone", cleanPhoneInput(v))} error={errors.contact_phone} />
        <TextInput id={`${prefix}-email`} label="Contact email (optional)" type="email" value={value.contact_email} onChange={(v) => set("contact_email", v)} error={errors.contact_email} />
      </div>
      <TextInput id={`${prefix}-web`} label="Website (optional)" value={value.website} onChange={(v) => set("website", v)} placeholder="example.org" />
      <Field id={`${prefix}-desc`} label="About the organization (optional)">
        <textarea
          id={`${prefix}-desc`}
          rows={3}
          maxLength={1000}
          value={value.description}
          onChange={(e) => set("description", e.target.value)}
          className="w-full rounded-md border border-input bg-card px-3 py-2 text-sm"
        />
      </Field>
      {allowSameLocation && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={value.sameLocation} onChange={(e) => set("sameLocation", e.target.checked)} className="size-4 accent-forest-700" />
          The organization is at my address
        </label>
      )}
      {!value.sameLocation && (
        <div className="rounded-lg border p-4">
          <p className="mb-3 text-sm font-medium">Organization address</p>
          <LocationPicker idPrefix={`${prefix}-loc`} value={value.location} onChange={(l) => set("location", l)} errors={errors.location} />
        </div>
      )}
    </div>
  );
}

// --- NGO ---------------------------------------------------------------------------
export interface NgoDraft {
  org: OrgDraft;
  service_radius_km: string;
  daily_meal_capacity: string;
  accepted_food_categories: string[];
}

export const emptyNgo = (): NgoDraft => ({ org: emptyOrg(), service_radius_km: "10", daily_meal_capacity: "", accepted_food_categories: [] });

export function validateNgo(d: NgoDraft) {
  return {
    org: validateOrg(d.org, { registrationRequired: true }),
    service_radius_km: positiveNumber(d.service_radius_km, "service radius", { min: 1 }),
    daily_meal_capacity: positiveNumber(d.daily_meal_capacity, "daily capacity", { min: 1, integer: true }),
    accepted_food_categories: d.accepted_food_categories.length ? undefined : "Choose at least one category.",
  };
}

export function NgoFields({ value, onChange, errors, foodCategories }: {
  value: NgoDraft;
  onChange: (v: NgoDraft) => void;
  errors?: ReturnType<typeof validateNgo>;
  foodCategories: Option[];
}) {
  return (
    <div className="space-y-5">
      <OrgFields
        prefix="ngo"
        value={value.org}
        onChange={(org) => onChange({ ...value, org })}
        errors={errors?.org ?? {}}
        registrationLabel="Registration number"
        registrationHint="Trust / society / Section 8 company registration, or your country's equivalent."
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextInput id="ngo-radius" label="Service radius (km)" type="number" min={1} inputMode="decimal" value={value.service_radius_km}
          onChange={(v) => onChange({ ...value, service_radius_km: v })} error={errors?.service_radius_km} hint="How far you can travel to collect food." />
        <TextInput id="ngo-capacity" label="Meals you can distribute per day" type="number" min={1} inputMode="numeric" value={value.daily_meal_capacity}
          onChange={(v) => onChange({ ...value, daily_meal_capacity: v })} error={errors?.daily_meal_capacity} />
      </div>
      <ChoiceChips legend="Food you can accept" options={foodCategories} selected={value.accepted_food_categories}
        onChange={(v) => onChange({ ...value, accepted_food_categories: v })} error={errors?.accepted_food_categories} />
    </div>
  );
}

// --- Recycler -----------------------------------------------------------------------
export interface RecyclerDraft {
  org: OrgDraft;
  service_radius_km: string;
  monthly_capacity_kg: string;
  accepted_ewaste_categories: string[];
}

export const emptyRecycler = (): RecyclerDraft => ({ org: emptyOrg(), service_radius_km: "25", monthly_capacity_kg: "", accepted_ewaste_categories: [] });

export function validateRecycler(d: RecyclerDraft) {
  return {
    org: validateOrg(d.org, { registrationRequired: true }),
    service_radius_km: positiveNumber(d.service_radius_km, "service radius", { min: 1 }),
    monthly_capacity_kg: positiveNumber(d.monthly_capacity_kg, "monthly capacity"),
    accepted_ewaste_categories: d.accepted_ewaste_categories.length ? undefined : "Choose at least one category.",
  };
}

export function RecyclerFields({ value, onChange, errors, ewasteCategories }: {
  value: RecyclerDraft;
  onChange: (v: RecyclerDraft) => void;
  errors?: ReturnType<typeof validateRecycler>;
  ewasteCategories: Option[];
}) {
  return (
    <div className="space-y-5">
      <OrgFields
        prefix="rec"
        value={value.org}
        onChange={(org) => onChange({ ...value, org })}
        errors={errors?.org ?? {}}
        registrationLabel="E-waste authorization / licence number"
        registrationHint="Issued by your pollution control board or equivalent authority."
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextInput id="rec-radius" label="Collection radius (km)" type="number" min={1} inputMode="decimal" value={value.service_radius_km}
          onChange={(v) => onChange({ ...value, service_radius_km: v })} error={errors?.service_radius_km} />
        <TextInput id="rec-capacity" label="Monthly processing capacity (kg)" type="number" min={1} inputMode="decimal" value={value.monthly_capacity_kg}
          onChange={(v) => onChange({ ...value, monthly_capacity_kg: v })} error={errors?.monthly_capacity_kg} />
      </div>
      <ChoiceChips legend="E-waste you accept" options={ewasteCategories} selected={value.accepted_ewaste_categories}
        onChange={(v) => onChange({ ...value, accepted_ewaste_categories: v })} error={errors?.accepted_ewaste_categories} />
    </div>
  );
}

// --- Food donor ------------------------------------------------------------------------
export interface DonorDraft {
  donor_type: string;
  business: OrgDraft;
}

export const emptyDonor = (): DonorDraft => ({ donor_type: "", business: emptyOrg() });

export function validateDonor(d: DonorDraft) {
  return {
    donor_type: d.donor_type ? undefined : "Choose what kind of donor you are.",
    business: d.donor_type && d.donor_type !== "individual" ? validateOrg(d.business, { registrationRequired: false }) : {},
  };
}

export function DonorFields({ value, onChange, errors, donorTypes }: {
  value: DonorDraft;
  onChange: (v: DonorDraft) => void;
  errors?: ReturnType<typeof validateDonor>;
  donorTypes: Option[];
}) {
  return (
    <div className="space-y-5">
      <ChoiceChips legend="I donate as" options={donorTypes} selected={value.donor_type ? [value.donor_type] : []}
        onChange={(v) => onChange({ ...value, donor_type: v[0] ?? "" })} error={errors?.donor_type} multiple={false} />
      {value.donor_type && value.donor_type !== "individual" && (
        <OrgFields
          prefix="biz"
          value={value.business}
          onChange={(business) => onChange({ ...value, business })}
          errors={errors?.business ?? {}}
          registrationLabel="Business licence number (optional)"
          registrationHint="e.g. food-safety licence. Helps NGOs trust your listings."
        />
      )}
    </div>
  );
}

// --- Volunteer ---------------------------------------------------------------------------
export interface VolunteerDraft {
  vehicle_type: string;
  availability_days: string[];
  service_radius_km: string;
}

export const emptyVolunteer = (): VolunteerDraft => ({ vehicle_type: "", availability_days: [], service_radius_km: "5" });

export const volunteerDraftFrom = (v: VolunteerDetails): VolunteerDraft => ({
  vehicle_type: v.vehicle_type,
  availability_days: v.availability_days,
  service_radius_km: String(v.service_radius_km),
});

export function validateVolunteer(d: VolunteerDraft) {
  return {
    vehicle_type: d.vehicle_type ? undefined : "Choose how you travel.",
    availability_days: d.availability_days.length ? undefined : "Choose at least one day.",
    service_radius_km: positiveNumber(d.service_radius_km, "travel radius", { min: 1 }),
  };
}

export const volunteerPayload = (d: VolunteerDraft) => ({
  vehicle_type: d.vehicle_type,
  availability_days: d.availability_days,
  service_radius_km: Number(d.service_radius_km),
});

export function VolunteerFields({ value, onChange, errors, vehicleTypes, weekdays }: {
  value: VolunteerDraft;
  onChange: (v: VolunteerDraft) => void;
  errors?: ReturnType<typeof validateVolunteer>;
  vehicleTypes: Option[];
  weekdays: Option[];
}) {
  return (
    <div className="space-y-5">
      <ChoiceChips legend="How do you travel?" options={vehicleTypes} selected={value.vehicle_type ? [value.vehicle_type] : []}
        onChange={(v) => onChange({ ...value, vehicle_type: v[0] ?? "" })} error={errors?.vehicle_type} multiple={false} />
      <ChoiceChips legend="Days you're usually available" options={weekdays} selected={value.availability_days}
        onChange={(v) => onChange({ ...value, availability_days: v })} error={errors?.availability_days} />
      <div className="sm:w-1/2">
        <TextInput id="vol-radius" label="How far you'll travel (km)" type="number" min={1} inputMode="decimal" value={value.service_radius_km}
          onChange={(v) => onChange({ ...value, service_radius_km: v })} error={errors?.service_radius_km} />
      </div>
    </div>
  );
}

/** True if a nested error object contains any message. */
export function hasErrors(e: unknown): boolean {
  if (!e) return false;
  if (typeof e === "string") return true;
  if (typeof e === "object") return Object.values(e as Record<string, unknown>).some(hasErrors);
  return false;
}

export type { LocationValue };
