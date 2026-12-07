import { useQueryClient } from "@tanstack/react-query";
import { Loader2, Plus, Sparkles, Trash2 } from "lucide-react";
import { numberError } from "@/utils/validation";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { useAuth } from "@/features/auth/AuthProvider";
import { EwasteGuide } from "@/features/ewaste/EwasteGuide";
import { CONDITIONS, ewasteKey, useEwasteCategories, type Classification, type EwasteRequest } from "@/features/ewaste/types";
import { PhotoUpload } from "@/features/food/PhotoUpload";
import { EMPTY_LOCATION, LocationPicker, toLocation, validateLocation, type LocationDraft, type LocationErrors } from "@/features/onboarding/LocationPicker";
import { Field, hasErrors, TextInput } from "@/features/onboarding/RoleFields";
import { api, errorMessage } from "@/services/api";

interface ItemDraft {
  key: number;
  photo_file_id: string | null;
  photo_url: string | null;
  classification: Classification | null;
  classifying: boolean;
  confirmed_category: string;
  quantity: string;
  approx_weight_kg: string;
  condition: string;
  description: string;
}

let nextKey = 1;
const emptyItem = (): ItemDraft => ({
  key: nextKey++, photo_file_id: null, photo_url: null, classification: null, classifying: false,
  confirmed_category: "", quantity: "1", approx_weight_kg: "", condition: "unknown", description: "",
});

const toLocal = (d: Date) => {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
};

function Suggestion({ c, chosen, onUse }: { c: Classification; chosen: string; onUse: (slug: string) => void }) {
  return (
    <div className="rounded-md border border-forest-100 bg-forest-50/60 p-3 text-sm" role="status">
      <p className="flex items-center gap-1.5 font-medium text-forest-900">
        <Sparkles className="size-4" aria-hidden="true" /> {c.message}
      </p>
      {c.top.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-2">
          {c.top.map((t) => (
            <button
              key={t.category}
              type="button"
              onClick={() => onUse(t.category)}
              className={`rounded-full border px-2.5 py-1 text-xs ${chosen === t.category ? "border-forest-700 bg-forest-700 text-white" : "bg-card hover:bg-muted"}`}
            >
              {t.label} · {Math.round(t.likelihood * 100)}%
            </button>
          ))}
        </div>
      )}
      {c.top.length > 0 && (
        <p className="mt-2 text-xs text-muted-foreground">
          Percentages are the model's own estimate ({c.model_version}), not a measured accuracy. You decide the category.
        </p>
      )}
    </div>
  );
}

export function NewEwasteRequestPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: categories } = useEwasteCategories();
  const [items, setItems] = useState<ItemDraft[]>(() => [emptyItem()]);
  const [location, setLocation] = useState<LocationDraft>(() => {
    const p = user?.profile;
    return p?.address_line && p.city && p.country && p.latitude != null
      ? { address_line: p.address_line, city: p.city, region: p.region, postal_code: p.postal_code, country: p.country, latitude: p.latitude, longitude: p.longitude }
      : { ...EMPTY_LOCATION };
  });
  const [from, setFrom] = useState(() => toLocal(new Date(Date.now() + 24 * 3600_000)));
  const [to, setTo] = useState(() => toLocal(new Date(Date.now() + 4 * 24 * 3600_000)));
  const [notes, setNotes] = useState("");
  const [errors, setErrors] = useState<Record<string, unknown>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const update = (key: number, patch: Partial<ItemDraft>) => setItems((list) => list.map((it) => (it.key === key ? { ...it, ...patch } : it)));

  const onPhoto = async (key: number, fileId: string | null, url: string | null) => {
    update(key, { photo_file_id: fileId, photo_url: url, classification: null });
    if (!fileId) return;
    update(key, { classifying: true });
    try {
      const { data } = await api.post<Classification>("/ewaste/classify", { file_id: fileId });
      setItems((list) => list.map((it) => (it.key === key ? {
        ...it, classification: data, classifying: false,
        // Pre-select only confident suggestions, and only if the user hasn't chosen yet.
        confirmed_category: it.confirmed_category || (data.status === "ok" && data.predicted_category ? data.predicted_category : ""),
      } : it)));
    } catch (err) {
      update(key, { classifying: false });
      setServerError(errorMessage(err));
    }
  };

  const validate = () => {
    const e: Record<string, unknown> = {};
    items.forEach((it) => {
      const ie: Record<string, string> = {};
      if (!it.confirmed_category) ie.category = "Choose a category.";
      const qErr = numberError(it.quantity, { min: 1, max: 1000, integer: true, label: "how many" });
      if (qErr) ie.quantity = qErr;
      if (it.approx_weight_kg) {
        const wErr = numberError(it.approx_weight_kg, { min: 0, minExclusive: true, max: 10_000, label: "a weight" });
        if (wErr) ie.weight = wErr;
      }
      if (Object.keys(ie).length) e[`item-${it.key}`] = ie;
    });
    const loc = validateLocation(location);
    if (Object.keys(loc).length) e.location = loc;
    if (!from || !to || new Date(to) <= new Date(from)) e.window = "The window must end after it starts.";
    else if (new Date(to) <= new Date()) e.window = "The window must end in the future.";
    return e;
  };

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    const e = validate();
    setErrors(e);
    if (hasErrors(e)) return window.scrollTo(0, 0);
    setSaving(true);
    setServerError(null);
    try {
      const { data } = await api.post<EwasteRequest>("/ewaste/requests", {
        items: items.map((it) => ({
          photo_file_id: it.photo_file_id,
          prediction_id: it.classification?.prediction_id ?? null,
          confirmed_category: it.confirmed_category,
          quantity: Number(it.quantity),
          approx_weight_kg: it.approx_weight_kg ? Number(it.approx_weight_kg) : null,
          condition: it.condition,
          description: it.description.trim() || null,
        })),
        pickup_location: toLocation(location),
        preferred_from: new Date(from).toISOString(),
        preferred_to: new Date(to).toISOString(),
        notes: notes.trim() || null,
      });
      qc.setQueryData(ewasteKey(data.id), data);
      void qc.invalidateQueries({ queryKey: ["ewaste", "mine"] });
      navigate(`/ewaste/requests/${data.id}`, { replace: true });
    } catch (err) {
      setServerError(errorMessage(err));
      window.scrollTo(0, 0);
    } finally {
      setSaving(false);
    }
  };

  const select = "flex h-10 w-full rounded-md border border-input bg-card px-3 text-sm";
  const e = errors as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">Request e-waste collection</h1>
      <p className="mt-1 text-muted-foreground">Add each kind of item. A photo helps us suggest the category, and you always confirm it.</p>

      <form onSubmit={submit} noValidate className="mt-6 space-y-8 rounded-2xl border bg-card p-5 shadow-sm sm:p-7">
        {serverError && <FormAlert>{serverError}</FormAlert>}
        {hasErrors(errors) && <FormAlert>Please fix the highlighted fields.</FormAlert>}

        <section className="space-y-4">
          <h2 className="font-semibold">Items</h2>
          {items.map((it, i) => {
            const ie = e[`item-${it.key}`] ?? {};
            return (
              <div key={it.key} className="space-y-4 rounded-lg border p-4">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-medium">Item {i + 1}</p>
                  {items.length > 1 && (
                    <Button type="button" variant="ghost" size="sm" onClick={() => setItems((l) => l.filter((x) => x.key !== it.key))}>
                      <Trash2 aria-hidden="true" /> Remove
                    </Button>
                  )}
                </div>
                <PhotoUpload purpose="ewaste_photo" value={it.photo_file_id} previewUrl={it.photo_url} onChange={(id, url) => void onPhoto(it.key, id, url)} />
                {it.classifying && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Getting a suggestion…</p>}
                {it.classification && <Suggestion c={it.classification} chosen={it.confirmed_category} onUse={(slug) => update(it.key, { confirmed_category: slug })} />}
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field id={`cat-${it.key}`} label="Category (your choice)" error={ie.category}>
                    <select id={`cat-${it.key}`} className={select} value={it.confirmed_category} onChange={(ev) => update(it.key, { confirmed_category: ev.target.value })} aria-invalid={ie.category ? true : undefined}>
                      <option value="">Choose…</option>
                      {categories?.map((c) => <option key={c.slug} value={c.slug}>{c.label}</option>)}
                    </select>
                  </Field>
                  <Field id={`cond-${it.key}`} label="Condition">
                    <select id={`cond-${it.key}`} className={select} value={it.condition} onChange={(ev) => update(it.key, { condition: ev.target.value })}>
                      {CONDITIONS.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
                    </select>
                  </Field>
                  <TextInput id={`qty-${it.key}`} label="Quantity" type="number" min={1} inputMode="numeric" value={it.quantity} onChange={(v) => update(it.key, { quantity: v })} error={ie.quantity} />
                  <TextInput id={`wt-${it.key}`} label="Approx. weight each, kg (if known)" type="number" min={0} step="any" inputMode="decimal" value={it.approx_weight_kg} onChange={(v) => update(it.key, { approx_weight_kg: v })} error={ie.weight} />
                </div>
                <TextInput id={`desc-${it.key}`} label="Description (optional)" placeholder="e.g. Dell laptop, screen cracked" value={it.description} onChange={(v) => update(it.key, { description: v })} maxLength={300} />
                {it.confirmed_category && <EwasteGuide slug={it.confirmed_category} />}
              </div>
            );
          })}
          <Button type="button" variant="outline" onClick={() => setItems((l) => [...l, emptyItem()])} disabled={items.length >= 50}>
            <Plus aria-hidden="true" /> Add another item
          </Button>
        </section>

        <section className="space-y-4">
          <h2 className="font-semibold">Pickup</h2>
          <LocationPicker idPrefix="ew-loc" value={location} onChange={setLocation} errors={e.location as LocationErrors | undefined} />
          <div className="grid gap-4 sm:grid-cols-2">
            <TextInput id="ew-from" label="Available from" type="datetime-local" value={from} onChange={setFrom} error={e.window} />
            <TextInput id="ew-to" label="Available until" type="datetime-local" value={to} onChange={setTo} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ew-notes">Notes for the collector (optional)</Label>
            <Input id="ew-notes" value={notes} onChange={(ev) => setNotes(ev.target.value)} maxLength={1000} placeholder="e.g. Ring the bell at Gate 2" />
          </div>
        </section>

        <div className="border-t pt-6">
          <p className="mb-3 text-xs text-muted-foreground">
            Your post (item, photo and an approximate area) is visible to the EcoLoop community. Your exact address and contact details go only to the recycler you choose.
          </p>
          <Button type="submit" disabled={saving || items.some((i) => i.classifying)}>
            {saving && <Loader2 className="animate-spin" aria-hidden="true" />} Continue to choose a recycler
          </Button>
        </div>
      </form>
    </div>
  );
}
