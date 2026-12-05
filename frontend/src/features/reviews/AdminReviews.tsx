import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EyeOff, Loader2, Eye, Star } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { relative } from "@/features/food/labels";
import { Stars, type Review } from "@/features/reviews/Reviews";
import { api, errorMessage } from "@/services/api";
import { cn } from "@/utils/cn";

interface AdminReview extends Review {
  subject_name: string;
  hidden_at: string | null;
  hidden_reason: string | null;
  donation_id: string | null;
  ewaste_request_id: string | null;
}

type Filter = "all" | "low" | "hidden";
type Context = "all" | "food" | "ewaste";

interface ReviewStats { total: number; average: number | null; hidden: number; low: number; food: number; ewaste: number }

function StatTile({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-lg border bg-card p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-0.5 text-xl font-semibold tabular-nums text-forest-950">{value}</p>
      {note && <p className="text-[11px] text-muted-foreground">{note}</p>}
    </div>
  );
}

/** Admin moderation: read every review and hide abusive ones (hidden reviews stop counting). */
export function AdminReviewsTab() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<Filter>("all");
  const [context, setContext] = useState<Context>("all");
  const params = {
    ...(filter === "low" ? { max_rating: 2, hidden: false } : filter === "hidden" ? { hidden: true } : {}),
    ...(context === "all" ? {} : { context }),
  };
  const { data, isPending, error } = useQuery({
    queryKey: ["admin", "reviews", filter, context],
    queryFn: async () => (await api.get<{ items: AdminReview[]; stats?: ReviewStats }>("/admin/reviews", { params })).data,
  });
  const st = data?.stats;
  const toggle = useMutation({
    mutationFn: async ({ id, hidden, reason }: { id: string; hidden: boolean; reason?: string }) =>
      (await api.post<AdminReview>(`/admin/reviews/${id}/visibility`, { hidden, reason: reason || null })).data,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["admin", "reviews"] });
      void qc.invalidateQueries({ queryKey: ["reviews"] });
    },
  });

  const hide = (r: AdminReview) => {
    const reason = window.prompt("Why hide this review? (shown in the audit log)", "Abusive or off-topic");
    if (reason === null) return;
    toggle.mutate({ id: r.id, hidden: true, reason });
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Reviews</CardTitle>
        <CardDescription>
          Donors and NGOs rate each other after completed donations; citizens and recyclers after completed e-waste collections.
          Hide abusive or off-topic reviews; hidden reviews no longer count towards ratings.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {st && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatTile label="Reviews" value={String(st.total)} note={`${st.food} food · ${st.ewaste} e-waste`} />
            <StatTile label="Average rating" value={st.average != null ? `${st.average.toFixed(1)} ★` : "–"} note="Visible reviews" />
            <StatTile label="1–2 stars" value={String(st.low)} note="Visible, worth a look" />
            <StatTile label="Hidden" value={String(st.hidden)} />
          </div>
        )}
        <div className="flex flex-wrap gap-3">
        <div role="tablist" aria-label="Filter reviews by type" className="inline-flex rounded-lg border p-1">
          {([["all", "Food and e-waste"], ["food", "Food"], ["ewaste", "E-waste"]] as [Context, string][]).map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={context === k} onClick={() => setContext(k)}
              className={cn("rounded-md px-3 py-1 text-sm", context === k ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>{label}</button>
          ))}
        </div>
        <div role="tablist" aria-label="Filter reviews" className="inline-flex rounded-lg border p-1">
          {([["all", "All"], ["low", "1–2 stars"], ["hidden", "Hidden"]] as [Filter, string][]).map(([k, label]) => (
            <button key={k} role="tab" aria-selected={filter === k} onClick={() => setFilter(k)}
              className={cn("rounded-md px-3 py-1 text-sm", filter === k ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>{label}</button>
          ))}
        </div>
        </div>
        {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
        {error && <FormAlert>{errorMessage(error)}</FormAlert>}
        {toggle.error && <FormAlert>{errorMessage(toggle.error)}</FormAlert>}
        {data?.items.length === 0 && <p className="py-6 text-center text-sm text-muted-foreground">No reviews here.</p>}
        <ul className="divide-y rounded-lg border">
          {data?.items.map((r) => (
            <li key={r.id} className={cn("flex flex-wrap items-start justify-between gap-3 p-4", r.hidden_at && "bg-muted/50")}>
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 text-sm">
                  <Stars value={r.rating} />
                  <span className="font-medium">{r.reviewer_name}</span>
                  <span className="text-muted-foreground">({{ donor: "donor", ngo: "NGO", citizen: "citizen", recycler: "recycler" }[r.reviewer_role]}) → {r.subject_name}</span>
                  <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{r.ewaste_request_id ? "E-waste" : "Food"}</span>
                  <span className="text-xs text-muted-foreground">· {relative(r.created_at)}</span>
                </p>
                {r.comment && <p className="mt-1 text-sm">{r.comment}</p>}
                <p className="mt-1 text-xs text-muted-foreground">
                  <Link to={r.ewaste_request_id ? `/ewaste/requests/${r.ewaste_request_id}` : `/food/donations/${r.donation_id}`} className="underline">{r.item_title ?? (r.ewaste_request_id ? "E-waste collection" : "Donation")}</Link>
                  {r.hidden_at && <> · Hidden {relative(r.hidden_at)}{r.hidden_reason && `: ${r.hidden_reason}`}</>}
                </p>
              </div>
              {r.hidden_at ? (
                <Button size="sm" variant="outline" disabled={toggle.isPending} onClick={() => toggle.mutate({ id: r.id, hidden: false })}><Eye aria-hidden="true" /> Show again</Button>
              ) : (
                <Button size="sm" variant="outline" disabled={toggle.isPending} onClick={() => hide(r)}><EyeOff aria-hidden="true" /> Hide</Button>
              )}
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

/** Overview card: rating health at a glance plus the latest reviews. */
export function ReviewsOverviewCard({ onSeeAll }: { onSeeAll: () => void }) {
  const { data, isPending, error } = useQuery({
    queryKey: ["admin", "reviews", "overview"],
    queryFn: async () => (await api.get<{ items: AdminReview[]; stats?: ReviewStats }>("/admin/reviews", { params: { limit: 4 } })).data,
  });
  const st = data?.stats;
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base"><Star className="size-4 text-forest-700" aria-hidden="true" /> Reviews</CardTitle>
            <CardDescription>Ratings between donors and NGOs, and citizens and recyclers</CardDescription>
          </div>
          <button type="button" onClick={onSeeAll} className="text-sm font-medium text-primary hover:underline">Moderate reviews</button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
        {error && <FormAlert>{errorMessage(error)}</FormAlert>}
        {st && (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <StatTile label="Reviews" value={String(st.total)} note={`${st.food} food · ${st.ewaste} e-waste`} />
            <StatTile label="Average" value={st.average != null ? `${st.average.toFixed(1)} ★` : "–"} />
            <StatTile label="1–2 stars" value={String(st.low)} />
            <StatTile label="Hidden" value={String(st.hidden)} />
          </div>
        )}
        {data && data.items.length === 0 && <p className="text-sm text-muted-foreground">No reviews yet.</p>}
        <ul className="divide-y text-sm">
          {data?.items.map((r) => (
            <li key={r.id} className={cn("py-2", r.hidden_at && "opacity-60")}>
              <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                <Stars value={r.rating} />
                <span className="font-medium">{r.reviewer_name}</span>
                <span className="text-muted-foreground">→ {r.subject_name}</span>
                <span className="text-xs text-muted-foreground">· {relative(r.created_at)}</span>
              </p>
              {r.comment && <p className="mt-0.5 line-clamp-2 text-muted-foreground">{r.comment}</p>}
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
