import { useQuery } from "@tanstack/react-query";
import { Loader2, Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { MapView } from "@/components/MapView";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { useAuth } from "@/features/auth/AuthProvider";
import { useCategories } from "@/features/food/api";
import { DonationCard, EmptyState } from "@/features/food/components";
import { DIETS, REQUEST_STATUS } from "@/features/food/labels";
import type { DonationList } from "@/features/food/types";
import { VerificationBadge } from "@/features/onboarding/VerificationBadge";
import { api, errorCode, errorMessage } from "@/services/api";

interface Filters {
  category: string;
  diet: string;
  radius_km: string;
  min_quantity: string;
  deadline_within_hours: string;
  sort: string;
}

const EMPTY: Filters = { category: "", diet: "", radius_km: "", min_quantity: "", deadline_within_hours: "", sort: "distance" };

export function DiscoverPage() {
  const { user } = useAuth();
  const ngo = user?.organizations.find((o) => o.kind === "ngo");
  const { data: categories } = useCategories();
  const [draft, setDraft] = useState<Filters>(EMPTY);
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [view, setView] = useState<"list" | "map">("list");

  const query = useQuery({
    queryKey: ["food", "discover", filters],
    queryFn: async () => {
      const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== ""));
      return (await api.get<DonationList>("/food/discover", { params })).data;
    },
    enabled: ngo?.verification_status === "verified",
    refetchInterval: 60_000,
  });

  if (!ngo) {
    return <div className="mx-auto max-w-xl px-4 py-16"><FormAlert>Only NGO accounts can browse donations.</FormAlert></div>;
  }
  if (ngo.verification_status !== "verified") {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <VerificationBadge status={ngo.verification_status} />
        <h1 className="mt-3 font-display text-2xl font-semibold text-forest-950">Waiting for verification</h1>
        <p className="mt-2 text-muted-foreground">
          Once the EcoLoop team verifies <strong>{ngo.name}</strong>, you'll be able to find and request donations near you.
          {ngo.verification_status === "rejected" && ngo.verification_note && <> Note: {ngo.verification_note}</>}
        </p>
        <Button asChild variant="outline" className="mt-5"><Link to="/account">Review your organization details</Link></Button>
      </div>
    );
  }

  const select = "flex h-10 w-full rounded-md border border-input bg-card px-3 text-sm";
  const set = (k: keyof Filters, v: string) => setDraft((f) => ({ ...f, [k]: v }));
  const items = query.data?.items ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-10 sm:px-6">
      <div>
        <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">Find food donations</h1>
        <p className="mt-1 text-muted-foreground">
          Within {draft.radius_km || ngo.service_radius_km} km of {ngo.name}. Distances are straight-line, not driving distance.
        </p>
      </div>

      <form
        className="grid gap-3 rounded-lg border bg-card p-4 sm:grid-cols-3 lg:grid-cols-6"
        onSubmit={(e) => {
          e.preventDefault();
          setFilters(draft);
        }}
      >
        <div className="space-y-1">
          <Label htmlFor="f-cat">Category</Label>
          <select id="f-cat" className={select} value={draft.category} onChange={(e) => set("category", e.target.value)}>
            <option value="">All</option>
            {categories?.map((c) => <option key={c.slug} value={c.slug}>{c.label}</option>)}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="f-diet">Diet</Label>
          <select id="f-diet" className={select} value={draft.diet} onChange={(e) => set("diet", e.target.value)}>
            <option value="">Any</option>
            {DIETS.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="f-radius">Radius (km)</Label>
          <Input id="f-radius" type="number" min={1} max={200} placeholder={String(ngo.service_radius_km ?? 25)} value={draft.radius_km} onChange={(e) => set("radius_km", e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="f-qty">Min. quantity</Label>
          <Input id="f-qty" type="number" min={1} value={draft.min_quantity} onChange={(e) => set("min_quantity", e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="f-deadline">Pickup within</Label>
          <select id="f-deadline" className={select} value={draft.deadline_within_hours} onChange={(e) => set("deadline_within_hours", e.target.value)}>
            <option value="">Any time</option>
            <option value="2">2 hours</option>
            <option value="6">6 hours</option>
            <option value="24">24 hours</option>
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="f-sort">Sort by</Label>
          <select id="f-sort" className={select} value={draft.sort} onChange={(e) => set("sort", e.target.value)}>
            <option value="distance">Nearest</option>
            <option value="deadline">Pickup soonest</option>
            <option value="newest">Newest</option>
          </select>
        </div>
        <div className="flex flex-wrap gap-2 sm:col-span-3 lg:col-span-6">
          <Button type="submit"><Search aria-hidden="true" /> Apply filters</Button>
          <Button type="button" variant="ghost" onClick={() => { setDraft(EMPTY); setFilters(EMPTY); }}>Reset</Button>
          <div className="ml-auto inline-flex rounded-md border p-0.5" role="tablist" aria-label="View">
            {(["list", "map"] as const).map((v) => (
              <button key={v} type="button" role="tab" aria-selected={view === v} onClick={() => setView(v)}
                className={`rounded px-3 py-1 text-sm ${view === v ? "bg-forest-800 text-white" : "text-muted-foreground"}`}>
                {v === "list" ? "List" : "Map"}
              </button>
            ))}
          </div>
        </div>
      </form>

      {query.isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {query.error && <FormAlert>{errorCode(query.error) === "ngo_not_verified" ? "Your NGO isn't verified yet." : errorMessage(query.error)}</FormAlert>}
      {query.data && items.length === 0 && (
        <EmptyState title="No donations match right now">Try a wider radius or fewer filters. This list refreshes every minute.</EmptyState>
      )}

      {view === "map" && items.length > 0 && (
        <MapView
          className="h-[28rem]"
          origin={[ngo.location.latitude, ngo.location.longitude]}
          originLabel={ngo.name}
          points={items.map((d) => ({ id: d.id, lat: d.approx_latitude, lng: d.approx_longitude, label: d.title, approximate: true, href: `/food/donations/${d.id}` }))}
        />
      )}
      {view === "list" && (
        <div className="space-y-3">
          {items.map((d) => (
            <DonationCard key={d.id} d={d}
              extra={d.my_request && d.my_request.status !== "withdrawn" ? (
                <p className="mt-2 text-sm font-medium text-forest-800">Your request: {REQUEST_STATUS[d.my_request.status]}</p>
              ) : null} />
          ))}
        </div>
      )}
    </div>
  );
}
