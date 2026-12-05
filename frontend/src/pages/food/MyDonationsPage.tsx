import { Loader2, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { useFoodSummary, useMyDonations } from "@/features/food/api";
import { DonationCard, EmptyState } from "@/features/food/components";
import type { DonationStatus } from "@/features/food/types";
import { errorMessage } from "@/services/api";
import { cn } from "@/utils/cn";

const TABS: { key: string; label: string; statuses: DonationStatus[] | null }[] = [
  { key: "active", label: "Active", statuses: ["draft", "available", "requested", "accepted", "pickup_assigned", "picked_up", "delivered"] },
  { key: "done", label: "Completed", statuses: ["completed"] },
  { key: "closed", label: "Closed", statuses: ["cancelled", "expired", "rejected"] },
  { key: "all", label: "All", statuses: null },
];

export function ImpactStrip({ scope }: { scope: "platform" | "mine" }) {
  const { data } = useFoodSummary(scope);
  if (!data) return null;
  const units = Object.entries(data.quantity_by_unit);
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 [&>*:last-child]:col-span-2 sm:[&>*:last-child]:col-span-1">
      <Stat label="Donations completed" value={String(data.completed_donations)} />
      <Stat label="Estimated meals" value={data.estimated_meals.toLocaleString()} note={data.estimated_meals_note} />
      <Stat
        label="Redistributed"
        value={units.length ? units.map(([u, q]) => `${q.toLocaleString()} ${u}`).join(" · ") : "—"}
      />
    </div>
  );
}

export function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="min-w-0 rounded-lg border bg-card p-3 sm:p-4">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 break-words text-xl font-semibold tabular-nums text-forest-950 sm:text-2xl">{value}</p>
      {note && <p className="mt-1 text-[11px] leading-snug text-muted-foreground">{note}</p>}
    </div>
  );
}

export function MyDonationsPage() {
  const [tab, setTab] = useState("active");
  const { data, isPending, error } = useMyDonations();
  const statuses = TABS.find((t) => t.key === tab)!.statuses;
  const items = data?.items.filter((d) => !statuses || statuses.includes(d.status)) ?? [];

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">My donations</h1>
          <p className="mt-1 text-muted-foreground">List surplus food and follow it to the people who need it.</p>
        </div>
        <Button asChild>
          <Link to="/food/donations/new">
            <Plus aria-hidden="true" /> New donation
          </Link>
        </Button>
      </div>

      <ImpactStrip scope="mine" />

      <div role="tablist" aria-label="Filter donations" className="inline-flex flex-wrap rounded-lg border bg-card p-1">
        {TABS.map((t) => (
          <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
            className={cn("rounded-md px-3 py-1.5 text-sm", tab === t.key ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>
            {t.label}
          </button>
        ))}
      </div>

      {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data && items.length === 0 && (
        <EmptyState title={tab === "active" ? "No active donations" : "Nothing here yet"}>
          {tab === "active" && "Have surplus food? List it and nearby verified NGOs can request it."}
        </EmptyState>
      )}
      <div className="space-y-3">
        {items.map((d) => {
          const pending = d.requests?.filter((r) => r.status === "pending").length ?? 0;
          return (
            <DonationCard key={d.id} d={d}
              extra={pending > 0 ? <p className="mt-2 text-sm font-medium text-amber-800">{pending} request{pending > 1 ? "s" : ""} waiting for you</p> : null} />
          );
        })}
      </div>
    </div>
  );
}
