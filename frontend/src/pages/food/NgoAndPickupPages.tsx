import { useQuery } from "@tanstack/react-query";
import { Loader2, Truck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { DonationCard, EmptyState } from "@/features/food/components";
import { REQUEST_STATUS } from "@/features/food/labels";
import type { DonationList } from "@/features/food/types";
import { api, errorMessage } from "@/services/api";
import { cn } from "@/utils/cn";

const ACTIVE = ["requested", "available", "accepted", "pickup_assigned", "picked_up", "delivered"];

/** NGO: donations it has requested, grouped into in-progress and history. */
export function NgoRequestsPage() {
  const [tab, setTab] = useState<"active" | "history">("active");
  const { data, isPending, error } = useQuery({
    queryKey: ["food", "ngo-donations"],
    queryFn: async () => (await api.get<DonationList>("/food/ngo/donations")).data,
  });
  const items = (data?.items ?? []).filter((d) => {
    const live = ACTIVE.includes(d.status) && d.my_request && ["pending", "accepted"].includes(d.my_request.status);
    return tab === "active" ? live : !live;
  });

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">Our requests</h1>
          <p className="mt-1 text-muted-foreground">Donations your NGO has asked for, and pickups in progress.</p>
        </div>
        <Button asChild><Link to="/food/discover">Find donations</Link></Button>
      </div>
      <div role="tablist" aria-label="Filter" className="inline-flex rounded-lg border bg-card p-1">
        {(["active", "history"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={cn("rounded-md px-3 py-1.5 text-sm", tab === t ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>
            {t === "active" ? "In progress" : "History"}
          </button>
        ))}
      </div>
      {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data && items.length === 0 && <EmptyState title={tab === "active" ? "Nothing in progress" : "No history yet"}>Requests you make appear here.</EmptyState>}
      <div className="space-y-3">
        {items.map((d) => (
          <DonationCard key={d.id} d={d}
            extra={d.my_request ? <p className="mt-2 text-sm font-medium text-forest-800">Request: {REQUEST_STATUS[d.my_request.status]}</p> : null} />
        ))}
      </div>
    </div>
  );
}

/** Volunteers (and NGO teams): pickups assigned to me. */
export function MyPickupsPage() {
  const { data, isPending, error } = useQuery({
    queryKey: ["food", "pickups"],
    queryFn: async () => (await api.get<DonationList>("/food/pickups/mine")).data,
  });
  const active = data?.items.filter((d) => d.status === "pickup_assigned" || d.status === "picked_up") ?? [];
  const past = data?.items.filter((d) => !(d.status === "pickup_assigned" || d.status === "picked_up")) ?? [];

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-10 sm:px-6">
      <div>
        <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">My pickups</h1>
        <p className="mt-1 text-muted-foreground">Donations you've been asked to collect and deliver.</p>
      </div>
      {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data && data.items.length === 0 && (
        <EmptyState icon={Truck} title="No pickups assigned">NGOs near you can assign pickups to you. They'll show up here.</EmptyState>
      )}
      {active.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-semibold">To do</h2>
          {active.map((d) => (
            <DonationCard key={d.id} d={d}
              extra={d.location ? <p className="mt-2 text-sm">Collect from {d.location.address_line}{d.accepted_ngo && ` → deliver to ${d.accepted_ngo.name}`}</p> : null} />
          ))}
        </section>
      )}
      {past.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-semibold">Activity history</h2>
          {past.map((d) => <DonationCard key={d.id} d={d} />)}
        </section>
      )}
    </div>
  );
}
