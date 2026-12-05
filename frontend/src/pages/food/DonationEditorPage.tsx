import { useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { useAuth } from "@/features/auth/AuthProvider";
import { foodKeys, useDonation } from "@/features/food/api";
import { DonationForm } from "@/features/food/DonationForm";
import type { Donation } from "@/features/food/types";
import { api, errorMessage } from "@/services/api";

export function DonationEditorPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const existing = useDonation(id ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!user) return null;
  if (id && existing.isPending) {
    return <p className="flex items-center justify-center gap-2 py-20 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>;
  }
  if (id && (existing.error || !existing.data)) {
    return <div className="mx-auto max-w-xl px-4 py-16"><FormAlert>{errorMessage(existing.error)}</FormAlert></div>;
  }
  const current = existing.data;
  if (current && !["draft", "available"].includes(current.status)) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <FormAlert>This donation can't be edited any more because an NGO has requested it.</FormAlert>
        <Link to={`/food/donations/${current.id}`} className="mt-4 inline-block text-primary underline">Back to the donation</Link>
      </div>
    );
  }

  const submit = async (body: Record<string, unknown>, publish: boolean) => {
    setSaving(true);
    setError(null);
    try {
      let saved: Donation;
      if (current) {
        saved = (await api.put<Donation>(`/food/donations/${current.id}`, body)).data;
        if (publish && saved.status === "draft") saved = (await api.post<Donation>(`/food/donations/${current.id}/publish`)).data;
      } else {
        saved = (await api.post<Donation>("/food/donations", { ...body, publish })).data;
      }
      qc.setQueryData(foodKeys.donation(saved.id), saved);
      void qc.invalidateQueries({ queryKey: ["food", "mine"] });
      navigate(`/food/donations/${saved.id}`, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      window.scrollTo(0, 0);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">{current ? "Edit donation" : "New food donation"}</h1>
      <p className="mt-1 text-muted-foreground">Nearby verified NGOs will be able to request it once it's published.</p>
      <div className="mt-6 rounded-2xl border bg-card p-5 shadow-sm sm:p-7">
        <DonationForm user={user} existing={current} saving={saving} serverError={error} onSubmit={submit} />
      </div>
    </div>
  );
}
