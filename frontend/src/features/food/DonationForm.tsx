import { Loader2 } from "lucide-react";
import { useState } from "react";
import { numberError } from "@/utils/validation";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { useCategories } from "@/features/food/api";
import { DIETS, STORAGE, UNITS } from "@/features/food/labels";
import { ListingAssistant } from "@/features/food/ListingAssistant";
import { PhotoUpload } from "@/features/food/PhotoUpload";
import type { Donation } from "@/features/food/types";
import { EMPTY_LOCATION, LocationPicker, toLocation, validateLocation, type LocationDraft, type LocationErrors } from "@/features/onboarding/LocationPicker";
import { ChoiceChips, Field, hasErrors, TextInput } from "@/features/onboarding/RoleFields";
import type { Me } from "@/types/auth";

/** <input type="datetime-local"> value for a Date, in the browser's timezone. */
function toLocalInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
const fromLocalInput = (v: string) => (v ? new Date(v) : null);

interface Draft {
  title: string;
  description: string;
  category: string;
  diet: string;
  quantity: string;
  quantity_unit: string;
  prepared_at: string;
  storage_method: string;
  storage_temperature_c: string;
  safe_until: string;
  pickup_deadline: string;
  pickup_notes: string;
  organization_id: string;
  photo_file_id: string | null;
  photo_url: string | null;
  location: LocationDraft;
}

function initial(user: Me, existing?: Donation): Draft {
  if (existing) {
    return {
      title: existing.title,
      description: existing.description ?? "",
      category: existing.category,
      diet: existing.diet,
      quantity: String(existing.quantity),
      quantity_unit: existing.quantity_unit,
      prepared_at: toLocalInput(new Date(existing.prepared_at)),
      storage_method: existing.storage_method,
      storage_temperature_c: existing.storage_temperature_c != null ? String(existing.storage_temperature_c) : "",
      safe_until: existing.safe_until ? toLocalInput(new Date(existing.safe_until)) : "",
      pickup_deadline: toLocalInput(new Date(existing.pickup_deadline)),
      pickup_notes: existing.pickup_notes ?? "",
      organization_id: "",
      photo_file_id: existing.photo_file_id,
      photo_url: existing.photo_url,
      location: existing.location ? { ...existing.location } : { ...EMPTY_LOCATION },
    };
  }
  const business = user.organizations.find((o) => o.kind === "food_business");
  const p = user.profile;
  const home: LocationDraft =
    business?.location ??
    (p?.address_line && p.city && p.country && p.latitude != null
      ? { address_line: p.address_line, city: p.city, region: p.region, postal_code: p.postal_code, country: p.country, latitude: p.latitude, longitude: p.longitude }
      : { ...EMPTY_LOCATION });
  return {
    title: "",
    description: "",
    category: "",
    diet: "",
    quantity: "",
    quantity_unit: "plates",
    prepared_at: toLocalInput(new Date(Date.now() - 60 * 60_000)),
    storage_method: "",
    storage_temperature_c: "",
    safe_until: "",
    pickup_deadline: toLocalInput(new Date(Date.now() + 3 * 60 * 60_000)),
    pickup_notes: "",
    organization_id: business?.id ?? "",
    photo_file_id: null,
    photo_url: null,
    location: { ...home },
  };
}

type Errors = Record<string, string | undefined> & { location?: LocationErrors };

function validate(d: Draft): Errors {
  const e: Errors = {};
  if (d.title.trim().length < 3) e.title = "Give the donation a short title.";
  else if (d.title.trim().length > 120) e.title = "Keep the title under 120 characters.";
  if (!d.category) e.category = "Choose a category.";
  if (!d.diet) e.diet = "Choose one.";
  const qErr = numberError(d.quantity, { min: 0, minExclusive: true, max: 100_000, label: "how much there is" });
  if (qErr) e.quantity = qErr;
  if (!d.storage_method) e.storage_method = "Choose how it's stored.";
  const prepared = fromLocalInput(d.prepared_at);
  const deadline = fromLocalInput(d.pickup_deadline);
  const safe = fromLocalInput(d.safe_until);
  if (!prepared) e.prepared_at = "Enter when it was prepared.";
  else if (prepared.getTime() > Date.now() + 5 * 60_000) e.prepared_at = "This can't be in the future.";
  if (!deadline) e.pickup_deadline = "Enter the latest pickup time.";
  else if (prepared && deadline <= prepared) e.pickup_deadline = "Must be after the preparation time.";
  if (safe && deadline && safe < deadline) e.safe_until = "Can't be earlier than the pickup deadline.";
  if (d.storage_temperature_c) {
    const tErr = numberError(d.storage_temperature_c, { min: -40, max: 100, label: "a temperature" });
    if (tErr) e.storage_temperature_c = tErr;
  }
  const loc = validateLocation(d.location);
  if (Object.keys(loc).length) e.location = loc;
  return e;
}

export function DonationForm({
  user,
  existing,
  saving,
  serverError,
  onSubmit,
}: {
  user: Me;
  existing?: Donation;
  saving: boolean;
  serverError: string | null;
  onSubmit: (body: Record<string, unknown>, publish: boolean) => void;
}) {
  const { data: categories } = useCategories();
  const [d, setD] = useState<Draft>(() => initial(user, existing));
  const [errors, setErrors] = useState<Errors>({});
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((cur) => ({ ...cur, [k]: v }));
  const businesses = user.organizations.filter((o) => o.kind === "food_business");

  const submit = (publish: boolean) => {
    const errs = validate(d);
    setErrors(errs);
    if (hasErrors(errs)) {
      window.scrollTo(0, 0);
      return;
    }
    onSubmit(
      {
        title: d.title.trim(),
        description: d.description.trim() || null,
        category: d.category,
        diet: d.diet,
        quantity: Number(d.quantity),
        quantity_unit: d.quantity_unit,
        prepared_at: fromLocalInput(d.prepared_at)!.toISOString(),
        storage_method: d.storage_method,
        storage_temperature_c: d.storage_temperature_c ? Number(d.storage_temperature_c) : null,
        safe_until: d.safe_until ? fromLocalInput(d.safe_until)!.toISOString() : null,
        pickup_deadline: fromLocalInput(d.pickup_deadline)!.toISOString(),
        photo_file_id: d.photo_file_id,
        pickup_location: toLocation(d.location),
        pickup_notes: d.pickup_notes.trim() || null,
        organization_id: d.organization_id || null,
      },
      publish,
    );
  };

  const select = "flex h-10 w-full rounded-md border border-input bg-card px-3 text-sm";

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        submit(true);
      }}
      className="space-y-8"
    >
      {serverError && <FormAlert>{serverError}</FormAlert>}
      {hasErrors(errors) && <FormAlert>Please fix the highlighted fields.</FormAlert>}

      <section className="space-y-4">
        <h2 className="font-semibold">What are you donating?</h2>
        {!existing && (
          <ListingAssistant
            onApply={(sug) => {
              // Only fill fields that are still empty; never overwrite what the donor typed.
              const filled: string[] = [];
              const next = { ...d };
              if (sug.title && !d.title.trim()) { next.title = sug.title; filled.push("title"); }
              if (sug.description && !d.description.trim()) { next.description = sug.description; filled.push("description"); }
              if (sug.category && !d.category) { next.category = sug.category; filled.push("category"); }
              if (sug.diet && !d.diet) { next.diet = sug.diet; filled.push("diet"); }
              if (sug.quantity && !d.quantity) {
                next.quantity = String(sug.quantity);
                if (sug.quantity_unit) next.quantity_unit = sug.quantity_unit;
                filled.push("quantity");
              }
              setD(next);
              return filled;
            }}
          />
        )}
        <TextInput id="don-title" label="Title" placeholder="e.g. Veg biryani from lunch buffet" value={d.title} onChange={(v) => set("title", v)} error={errors.title} maxLength={120} />
        <Field id="don-desc" label="Description (optional)">
          <textarea id="don-desc" rows={3} maxLength={2000} value={d.description} onChange={(e) => set("description", e.target.value)}
            className="w-full rounded-md border border-input bg-card px-3 py-2 text-sm" placeholder="What's included, how it's packed, allergens you know of…" />
        </Field>
        {categories && (
          <ChoiceChips legend="Category" multiple={false} options={categories.map((c) => ({ value: c.slug, label: c.label }))}
            selected={d.category ? [d.category] : []} onChange={(v) => set("category", v[0] ?? "")} error={errors.category} />
        )}
        <ChoiceChips legend="Diet" multiple={false} options={DIETS} selected={d.diet ? [d.diet] : []} onChange={(v) => set("diet", v[0] ?? "")} error={errors.diet} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput id="don-qty" label="Quantity" type="number" min={0} step="any" inputMode="decimal" value={d.quantity} onChange={(v) => set("quantity", v)} error={errors.quantity} />
          <Field id="don-unit" label="Unit">
            <select id="don-unit" className={select} value={d.quantity_unit} onChange={(e) => set("quantity_unit", e.target.value)}>
              {UNITS.map((u) => <option key={u.value} value={u.value}>{u.label}</option>)}
            </select>
          </Field>
        </div>
        {businesses.length > 0 && (
          <Field id="don-org" label="Donating as">
            <select id="don-org" className={select} value={d.organization_id} onChange={(e) => set("organization_id", e.target.value)}>
              <option value="">Myself</option>
              {businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </Field>
        )}
        <div>
          <Label>Photo (recommended)</Label>
          <div className="mt-1.5">
            <PhotoUpload purpose="food_photo" value={d.photo_file_id} previewUrl={d.photo_url}
              onChange={(id, url) => setD((cur) => ({ ...cur, photo_file_id: id, photo_url: url }))} />
          </div>
        </div>
      </section>

      <section className="space-y-4">
        <h2 className="font-semibold">Timing and storage</h2>
        <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">
          Enter what you know. EcoLoop never judges food safety; the receiving NGO checks the food on collection under applicable food-safety rules.
        </p>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput id="don-prep" label="Prepared at" type="datetime-local" value={d.prepared_at} onChange={(v) => set("prepared_at", v)} error={errors.prepared_at} />
          <TextInput id="don-deadline" label="Latest pickup time" type="datetime-local" value={d.pickup_deadline} onChange={(v) => set("pickup_deadline", v)} error={errors.pickup_deadline} />
          <Field id="don-storage" label="How is it stored?" error={errors.storage_method}>
            <select id="don-storage" className={select} value={d.storage_method} onChange={(e) => set("storage_method", e.target.value)} aria-invalid={errors.storage_method ? true : undefined}>
              <option value="">Choose…</option>
              {STORAGE.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select>
          </Field>
          <TextInput id="don-temp" label="Storage temperature °C (if known)" type="number" step="any" inputMode="decimal" value={d.storage_temperature_c} onChange={(v) => set("storage_temperature_c", v)} error={errors.storage_temperature_c} />
          <TextInput id="don-safe" label="Safe until (optional, your own judgement)" type="datetime-local" value={d.safe_until} onChange={(v) => set("safe_until", v)} error={errors.safe_until} />
        </div>
      </section>

      <section className="space-y-4">
        <h2 className="font-semibold">Pickup location</h2>
        <p className="text-sm text-muted-foreground">NGOs see only the area until you accept their request; the exact address is shared with the accepted NGO and its collector.</p>
        <LocationPicker idPrefix="don-loc" value={d.location} onChange={(v) => set("location", v)} errors={errors.location} />
        <Field id="don-notes" label="Pickup instructions (optional)">
          <Input id="don-notes" value={d.pickup_notes} onChange={(e) => set("pickup_notes", e.target.value)} maxLength={1000} placeholder="e.g. Ask for Ravi at the kitchen door" />
        </Field>
      </section>

      <p className="border-t pt-6 text-xs text-muted-foreground">
        Published donations (details, photo and an approximate area) are visible to everyone on EcoLoop. Your exact address and phone number go only to the NGO you accept.
      </p>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={saving}>
          {saving && <Loader2 className="animate-spin" aria-hidden="true" />}
          {existing && existing.status !== "draft" ? "Save changes" : "Publish donation"}
        </Button>
        {(!existing || existing.status === "draft") && (
          <Button type="button" variant="outline" disabled={saving} onClick={() => submit(false)}>
            Save as draft
          </Button>
        )}
      </div>
    </form>
  );
}
