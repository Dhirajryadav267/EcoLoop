import { useQueries, useQuery } from "@tanstack/react-query";
import { Loader2, MessageSquareQuote, Star } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { useAuth } from "@/features/auth/AuthProvider";
import { ratingSubjects } from "@/features/history/DashboardCards";
import { EmptyState } from "@/features/food/components";
import { ReviewItem, ReviewsDialog, Stars, summaryUrl, type RatingSummary, type ReviewSubject } from "@/features/reviews/Reviews";
import type { HistoryEntry } from "@/pages/app/HistoryPage";
import { api, errorMessage } from "@/services/api";
import { cn } from "@/utils/cn";

/** Your ratings in each role, everything waiting for your rating, and all reviews about you. */
export function ReviewsPage() {
  const { user } = useAuth();
  const subjects = user ? ratingSubjects(user) : [];
  const [open, setOpen] = useState<ReviewSubject | null>(null);
  const [filter, setFilter] = useState<number>(-1);
  const toRate = useQuery({
    queryKey: ["history", "to-rate"],
    queryFn: async () => (await api.get<{ items: HistoryEntry[] }>("/history", { params: { limit: 200 } })).data.items.filter((e) => e.can_rate),
  });
  const results = useQueries({
    queries: subjects.map((s) => ({
      queryKey: ["reviews", s.kind, s.id, s.context ?? "all"],
      queryFn: async () => (await api.get<RatingSummary>(summaryUrl(s))).data,
    })),
  });
  const reviews = results.flatMap((r, i) => (filter === -1 || filter === i ? r.data?.reviews ?? [] : []).map((rv) => ({ rv, label: subjects[i]!.label })))
    .sort((a, b) => b.rv.created_at.localeCompare(a.rv.created_at));
  const loading = results.some((r) => r.isPending);
  if (!user) return null;

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-8 sm:px-6 sm:py-10">
      <div>
        <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">Reviews</h1>
        <p className="mt-1 text-muted-foreground">After each completed donation or collection, both sides rate each other once.</p>
      </div>

      {toRate.error && <FormAlert>{errorMessage(toRate.error)}</FormAlert>}
      {toRate.data && toRate.data.length > 0 && (
        <section aria-labelledby="to-rate" className="rounded-2xl border border-amber-200 bg-amber-50/60 p-4 sm:p-5">
          <h2 id="to-rate" className="font-semibold text-amber-950">Waiting for your rating ({toRate.data.length})</h2>
          <ul className="mt-2 divide-y divide-amber-200/70">
            {toRate.data.map((e) => (
              <li key={`${e.kind}-${e.id}`} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                <span className="min-w-0">
                  <span className="font-medium">{e.title}</span>
                  <span className="block text-xs text-amber-900/80">{e.people.map((p) => `${p.label}: ${p.name}`).join(" · ")}</span>
                </span>
                <Link to={`${e.link}#reviews`} className="inline-flex items-center gap-1 rounded-md bg-forest-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-forest-900">
                  <Star className="size-3.5" aria-hidden="true" /> Rate now
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {subjects.length === 0 ? (
        <EmptyState icon={MessageSquareQuote} title="You aren't rated in your current roles">
          Donors, NGOs, citizens and recyclers are rated after completed work. {user.roles.includes("volunteer") && "Volunteers aren't rated; your pickups appear in your history."}
        </EmptyState>
      ) : (
        <>
          <ul className="grid gap-3 sm:grid-cols-2">
            {subjects.map((s, i) => {
              const r = results[i]?.data?.rating;
              return (
                <li key={s.kind + s.id + (s.context ?? "")} className="rounded-2xl border bg-card p-4">
                  <p className="text-sm text-muted-foreground">{s.label}</p>
                  <div className="mt-1 flex items-end gap-2">
                    <span className="font-display text-3xl font-semibold text-forest-950">{r?.average?.toFixed(1) ?? "–"}</span>
                    <span className="pb-1"><Stars value={r?.average ?? 0} size="md" /></span>
                  </div>
                  <p className="text-xs text-muted-foreground">{r ? (r.count ? `${r.count} review${r.count === 1 ? "" : "s"}` : "No reviews yet") : "Loading…"}</p>
                  {r && r.count > 0 && <button type="button" onClick={() => setOpen(s)} className="mt-1 text-sm font-medium text-primary hover:underline">Star breakdown</button>}
                </li>
              );
            })}
          </ul>

          <section aria-labelledby="about-you" className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="about-you" className="font-semibold text-forest-950">Reviews about you</h2>
              {subjects.length > 1 && (
                <div role="tablist" aria-label="Filter reviews" className="flex max-w-full overflow-x-auto rounded-lg border bg-card p-1">
                  {[{ label: "All", i: -1 }, ...subjects.map((s, i) => ({ label: s.label.replace(/^As an? /, ""), i }))].map((t) => (
                    <button key={t.i} type="button" role="tab" aria-selected={filter === t.i} onClick={() => setFilter(t.i)}
                      className={cn("shrink-0 rounded-md px-3 py-1 text-sm capitalize", filter === t.i ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>{t.label}</button>
                  ))}
                </div>
              )}
            </div>
            {loading && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
            {!loading && reviews.length === 0 && <p className="rounded-2xl border border-dashed p-6 text-center text-sm text-muted-foreground">No reviews yet.</p>}
            {reviews.length > 0 && (
              <ul className="divide-y rounded-2xl border bg-card px-4">
                {reviews.map(({ rv, label }) => <ReviewItem key={rv.id + label} r={rv} showDonation label={subjects.length > 1 ? label : undefined} />)}
              </ul>
            )}
          </section>
        </>
      )}
      {open && <ReviewsDialog subject={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
