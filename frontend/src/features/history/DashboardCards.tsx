import { useQueries, useQuery } from "@tanstack/react-query";
import { History, Loader2, MessageSquareQuote, Star } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { relative } from "@/features/food/labels";
import { ReviewsDialog, Stars, summaryUrl, type RatingSummary, type ReviewSubject } from "@/features/reviews/Reviews";
import type { HistoryEntry } from "@/pages/app/HistoryPage";
import { api, errorMessage } from "@/services/api";
import type { Me } from "@/types/auth";
import { cn } from "@/utils/cn";

const ROLE: Record<NonNullable<HistoryEntry["your_role"]>, string> = {
  donor: "You donated", ngo: "Your NGO received", collector: "You collected", citizen: "You recycled", recycler: "You recycled for them",
};
const status = (s: string) => (s.charAt(0).toUpperCase() + s.slice(1)).replace(/_/g, " ");

function Panel({ title, icon: Icon, action, children }: { title: string; icon: typeof History; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="flex min-w-0 flex-col rounded-2xl border bg-card p-4 sm:p-5" aria-label={title}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-semibold text-forest-950"><Icon className="size-4 text-forest-700" aria-hidden="true" /> {title}</h2>
        {action}
      </div>
      <div className="mt-3 flex-1">{children}</div>
    </section>
  );
}

/** Dashboard: the latest things this person took part in, and who was involved. */
export function RecentHistoryPanel() {
  const { data, isPending, error } = useQuery({
    queryKey: ["history", "dashboard"],
    queryFn: async () => (await api.get<{ items: HistoryEntry[] }>("/history", { params: { limit: 5 } })).data,
  });
  const toRate = data?.items.filter((e) => e.can_rate).length ?? 0;
  return (
    <Panel title="Your recent history" icon={History}
      action={<Link to="/history" className="text-sm font-medium text-primary hover:underline">See all</Link>}>
      {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data && data.items.length === 0 && (
        <p className="text-sm text-muted-foreground">Nothing yet. Donations, pickups and e-waste collections you take part in will show here, with who donated, received and collected each one.</p>
      )}
      {toRate > 0 && (
        <p className="mb-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {toRate} completed {toRate === 1 ? "item is" : "items are"} waiting for your rating.
        </p>
      )}
      <ul className="divide-y text-sm">
        {data?.items.map((e) => (
          <li key={`${e.kind}-${e.id}-${e.your_role}`} className="py-2.5">
            <div className="flex items-start justify-between gap-3">
              <Link to={e.link} className="min-w-0 truncate font-medium text-forest-950 hover:underline">{e.title}</Link>
              <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-[11px]", e.completed ? "bg-forest-100 text-forest-800" : "bg-muted text-muted-foreground")}>{status(e.status)}</span>
            </div>
            <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">
              {e.your_role && <span className="font-medium text-forest-800">{ROLE[e.your_role]}</span>}
              {e.people.filter((p) => !(e.your_role === "donor" && p.label === "Donated by") && !(e.your_role === "citizen" && p.label === "Requested by"))
                .map((p) => ` · ${p.label}: ${p.name}`).join("")}
              {` · ${relative(e.date)}`}
            </p>
            {e.can_rate && (
              <Link to={`${e.link}#reviews`} className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
                <Star className="size-3.5" aria-hidden="true" /> Rate now
              </Link>
            )}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function ratingSubjects(user: Me): (ReviewSubject & { label: string })[] {
  return [
    ...(user.roles.includes("food_donor") ? [{ kind: "user" as const, id: user.id, context: "food" as const, label: "As a food donor" }] : []),
    ...(user.roles.includes("citizen") ? [{ kind: "user" as const, id: user.id, context: "ewaste" as const, label: "As an e-waste requester" }] : []),
    ...user.organizations.filter((o) => o.kind === "ngo" || o.kind === "recycler").map((o) => ({ kind: "organization" as const, id: o.id, label: o.name })),
  ];
}

/** Dashboard: this person's ratings in each role, and the newest reviews about them. */
export function ReviewsPanel({ user }: { user: Me }) {
  const subjects = ratingSubjects(user);
  const [open, setOpen] = useState<ReviewSubject | null>(null);
  const results = useQueries({
    queries: subjects.map((s) => ({
      queryKey: ["reviews", s.kind, s.id, s.context ?? "all"],
      queryFn: async () => (await api.get<RatingSummary>(summaryUrl(s))).data,
    })),
  });
  const loading = results.some((r) => r.isPending);
  const latest = results.flatMap((r, i) => (r.data?.reviews ?? []).map((rv) => ({ rv, subject: subjects[i]! })))
    .sort((a, b) => b.rv.created_at.localeCompare(a.rv.created_at)).slice(0, 3);

  return (
    <Panel title="Your ratings & reviews" icon={MessageSquareQuote}
      action={subjects.length > 0 ? <Link to="/account" className="text-sm font-medium text-primary hover:underline">Account</Link> : undefined}>
      {subjects.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Ratings are for donors, NGOs, citizens and recyclers: after each completed donation or collection, both sides rate each other.
          {user.roles.includes("volunteer") && " Volunteers aren't rated; your pickups appear in your history."}
        </p>
      ) : (
        <>
          <ul className="grid gap-2 sm:grid-cols-2">
            {subjects.map((s, i) => {
              const r = results[i]?.data?.rating;
              return (
                <li key={s.kind + s.id + (s.context ?? "")}>
                  <button type="button" onClick={() => r && r.count > 0 && setOpen(s)} disabled={!r || r.count === 0}
                    className="w-full rounded-xl border p-3 text-left enabled:hover:bg-muted/50">
                    <p className="truncate text-xs text-muted-foreground">{s.label}</p>
                    <p className="mt-0.5 flex items-center gap-2">
                      <span className="font-display text-2xl font-semibold text-forest-950">{r?.average?.toFixed(1) ?? "–"}</span>
                      <Stars value={r?.average ?? 0} />
                    </p>
                    <p className="text-xs text-muted-foreground">{r ? (r.count ? `${r.count} review${r.count === 1 ? "" : "s"}` : "No reviews yet") : "Loading…"}</p>
                  </button>
                </li>
              );
            })}
          </ul>
          {!loading && latest.length === 0 && <p className="mt-3 text-sm text-muted-foreground">No reviews yet. They appear after completed work.</p>}
          {latest.length > 0 && (
            <ul className="mt-3 divide-y text-sm">
              {latest.map(({ rv }) => (
                <li key={rv.id} className="py-2">
                  <p className="flex flex-wrap items-center gap-x-2">
                    <Stars value={rv.rating} /> <span className="font-medium">{rv.reviewer_name}</span>
                    <span className="text-xs text-muted-foreground">· {relative(rv.created_at)}</span>
                  </p>
                  {rv.comment && <p className="mt-0.5 line-clamp-2 text-muted-foreground">“{rv.comment}”</p>}
                  {rv.item_title && <p className="text-xs text-muted-foreground">For {rv.item_title}</p>}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      {open && <ReviewsDialog subject={open} onClose={() => setOpen(null)} />}
    </Panel>
  );
}
