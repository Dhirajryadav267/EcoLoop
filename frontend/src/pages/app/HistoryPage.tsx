import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Cpu, History, Loader2, Star, UtensilsCrossed } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/features/food/components";
import { formatDateTime } from "@/features/food/labels";
import { Stars } from "@/features/reviews/Reviews";
import { api, errorMessage } from "@/services/api";
import { cn } from "@/utils/cn";

export interface HistoryEntry {
  kind: "food" | "ewaste";
  id: string;
  title: string;
  subtitle: string;
  status: string;
  your_role: "donor" | "ngo" | "collector" | "citizen" | "recycler" | null;
  people: { label: string; name: string }[];
  image_url: string | null;
  link: string;
  date: string;
  picked_up_at: string | null;
  delivered_at: string | null;
  completed: boolean;
  reviewed: boolean;
  can_rate: boolean;
  /** Admin lists only: the rating each side gave. */
  ratings?: { by: string; rating: number; hidden: boolean }[];
}

const ROLE: Record<NonNullable<HistoryEntry["your_role"]>, string> = {
  donor: "You donated", ngo: "Your NGO received", collector: "You collected", citizen: "Your e-waste", recycler: "Your recycler handled",
};

const ADMIN_ROLE: Record<NonNullable<HistoryEntry["your_role"]>, string> = {
  donor: "Donor", ngo: "Receiving NGO", collector: "Collector", citizen: "Requester", recycler: "Recycler",
};

const TABS = [
  { key: "all", label: "All" },
  { key: "food", label: "Food" },
  { key: "ewaste", label: "E-waste" },
] as const;

function statusLabel(s: string): string {
  const t = s.replace(/_/g, " ");
  return t.charAt(0).toUpperCase() + t.slice(1);
}

/** Everything the user took part in: who donated, who received, who picked it up, and when. */
export function HistoryPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]["key"]>("all");
  const { data, isPending, error } = useQuery({
    queryKey: ["history", tab],
    queryFn: async () => (await api.get<{ items: HistoryEntry[] }>("/history", { params: tab === "all" ? {} : { kind: tab } })).data,
  });

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-10 sm:px-6">
      <div>
        <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">History</h1>
        <p className="mt-1 text-muted-foreground">Every donation and collection you took part in, with who donated, who received it and who picked it up.</p>
      </div>

      <div role="tablist" aria-label="Filter history" className="inline-flex flex-wrap rounded-lg border bg-card p-1">
        {TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
            className={cn("rounded-md px-3 py-1.5 text-sm", tab === t.key ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>
            {t.label}
          </button>
        ))}
      </div>

      {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data && data.items.length === 0 && (
        <EmptyState icon={History} title="No history yet">
          Donations, pickups and e-waste collections you take part in will appear here.
        </EmptyState>
      )}

      <ul className="space-y-3">
        {data?.items.map((e) => <HistoryCard key={`${e.kind}-${e.id}-${e.your_role}`} e={e} />)}
      </ul>
    </div>
  );
}

export function HistoryCard({ e, viewer = "you" }: { e: HistoryEntry; viewer?: "you" | "admin" }) {
  const Icon = e.kind === "food" ? UtensilsCrossed : Cpu;
  return (
    <li className="rounded-lg border bg-card p-4">
      <div className="flex gap-3 sm:gap-4">
        {e.image_url
          ? <img src={e.image_url} alt="" loading="lazy" className="size-16 shrink-0 rounded-md object-cover sm:size-20" />
          : <span className="flex size-16 shrink-0 items-center justify-center rounded-md bg-muted sm:size-20"><Icon className="size-7 text-muted-foreground" aria-hidden="true" /></span>}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <Link to={e.link} className="font-medium text-forest-950 hover:underline">{e.title}</Link>
              <p className="text-sm text-muted-foreground">{e.subtitle}</p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {e.your_role && (
                <span className="rounded-full bg-lime-100 px-2 py-0.5 text-[11px] font-medium text-forest-900">
                  {viewer === "admin" ? ADMIN_ROLE[e.your_role] : ROLE[e.your_role]}
                </span>
              )}
              <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{e.kind === "food" ? "Food" : "E-waste"}</span>
              <Badge variant={e.completed ? "success" : "default"}>{statusLabel(e.status)}</Badge>
            </div>
          </div>

          <dl className="mt-3 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
            {e.people.map((p) => (
              <div key={p.label + p.name} className="flex min-w-0 gap-1.5">
                <dt className="shrink-0 whitespace-nowrap text-muted-foreground">{p.label}:</dt>
                <dd className="min-w-0 break-words font-medium">{p.name}</dd>
              </div>
            ))}
            {e.picked_up_at && (
              <div className="flex gap-1.5"><dt className="shrink-0 whitespace-nowrap text-muted-foreground">Picked up:</dt><dd>{formatDateTime(e.picked_up_at)}</dd></div>
            )}
            {e.delivered_at && (
              <div className="flex gap-1.5"><dt className="shrink-0 whitespace-nowrap text-muted-foreground">{e.kind === "food" ? "Delivered" : "Received"}:</dt><dd>{formatDateTime(e.delivered_at)}</dd></div>
            )}
          </dl>

          <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
            <span>{formatDateTime(e.date)}</span>
            {e.ratings?.map((r) => (
              <span key={r.by} className={cn("inline-flex items-center gap-1", r.hidden && "line-through opacity-60")} title={r.hidden ? "Hidden by an admin" : undefined}>
                {r.by}: <Stars value={r.rating} />
              </span>
            ))}
            {viewer === "admin" && e.completed && (e.ratings?.length ?? 0) === 0 && <span>No ratings yet</span>}
            {viewer === "you" && e.reviewed && <span className="inline-flex items-center gap-1 text-forest-800"><CheckCircle2 className="size-3.5" aria-hidden="true" /> You reviewed this</span>}
            {viewer === "you" && e.can_rate && (
              <Link to={`${e.link}#reviews`} className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
                <Star className="size-3.5" aria-hidden="true" /> Rate now
              </Link>
            )}
          </div>
        </div>
      </div>
    </li>
  );
}
