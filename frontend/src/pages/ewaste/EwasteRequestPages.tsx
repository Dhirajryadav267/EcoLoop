import { useQuery } from "@tanstack/react-query";
import { EwasteReviews, RatingBadge } from "@/features/reviews/Reviews";
import { cleanPhoneInput, numberError, PHONE_MAX_LENGTH, phoneError } from "@/utils/validation";
import { EwasteNextStep } from "@/components/NextStep";
import { Check, Cpu, Loader2, MapPin, Plus, Recycle, Sparkles } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { MapView } from "@/components/MapView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import {
  CONDITIONS,
  EWASTE_PROGRESS,
  EWASTE_STATUS,
  EWASTE_TIMELINE,
  useEwasteAction,
  useEwasteRequest,
  useEwasteSummary,
  type EwasteRequest,
  type EwasteStatus,
  type RecyclerMatch,
} from "@/features/ewaste/types";
import { EmptyState } from "@/features/food/components";
import { formatDateTime } from "@/features/food/labels";
import { Stat } from "@/pages/food/MyDonationsPage";
import { api, errorMessage } from "@/services/api";
import { cn } from "@/utils/cn";

export function EwasteStatusBadge({ status }: { status: EwasteStatus }) {
  const s = EWASTE_STATUS[status];
  return <Badge variant={s.tone}>{s.label}</Badge>;
}

function RequestCard({ r }: { r: EwasteRequest }) {
  const first = r.items[0];
  return (
    <Link to={`/ewaste/requests/${r.id}`} className="flex gap-4 rounded-lg border bg-card p-4 transition-colors hover:bg-muted/50">
      {first?.photo_url ? (
        <img src={first.photo_url} alt="" className="size-20 shrink-0 rounded-md object-cover" />
      ) : (
        <span className="flex size-20 shrink-0 items-center justify-center rounded-md bg-emerald-50 text-emerald-800"><Cpu className="size-7" aria-hidden="true" /></span>
      )}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <p className="font-medium">{r.items.map((i) => `${i.quantity} × ${i.confirmed_label}`).join(", ")}</p>
          <EwasteStatusBadge status={r.status} />
        </div>
        <p className="mt-1 text-sm text-muted-foreground">
          {r.city}{r.distance_km != null && ` · ${r.distance_km} km (straight line)`}
          {r.estimated_weight_kg != null && ` · ~${r.estimated_weight_kg} kg`} · requested {formatDateTime(r.created_at)}
        </p>
        {r.pickup && <p className="mt-1 text-sm">Pickup {formatDateTime(r.pickup.scheduled_for)}</p>}
      </div>
    </Link>
  );
}

// --- Citizen list ----------------------------------------------------------------------------
export function MyEwasteRequestsPage() {
  const { data, isPending, error } = useQuery({
    queryKey: ["ewaste", "mine"],
    queryFn: async () => (await api.get<{ items: EwasteRequest[] }>("/ewaste/requests/mine")).data,
  });
  const summary = useEwasteSummary("mine").data;

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">My e-waste collections</h1>
          <p className="mt-1 text-muted-foreground">Give unwanted electronics a responsible path to recycling.</p>
        </div>
        <Button asChild><Link to="/ewaste/requests/new"><Plus aria-hidden="true" /> New collection request</Link></Button>
      </div>
      {summary && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 [&>*:last-child]:col-span-2 sm:[&>*:last-child]:col-span-1">
          <Stat label="Collections completed" value={String(summary.completed_collections)} />
          <Stat label="Items recycled" value={String(summary.items_collected)} />
          <Stat label="Weight recycled" value={`${summary.recycled_weight_kg} kg`} note={summary.recycled_weight_note} />
        </div>
      )}
      {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data && data.items.length === 0 && <EmptyState icon={Recycle} title="No collection requests yet">Old phones, chargers, laptops? Request a pickup by a recycler near you.</EmptyState>}
      <div className="space-y-3">{data?.items.map((r) => <RequestCard key={r.id} r={r} />)}</div>
    </div>
  );
}

// --- Recycler list ---------------------------------------------------------------------------
export function RecyclerRequestsPage() {
  const [tab, setTab] = useState<"new" | "active" | "done">("new");
  const { data, isPending, error } = useQuery({
    queryKey: ["ewaste", "recycler"],
    queryFn: async () => (await api.get<{ items: EwasteRequest[] }>("/ewaste/recycler/requests")).data,
    refetchInterval: 15_000,
  });
  const groups = {
    new: (s: EwasteStatus) => s === "matched",
    active: (s: EwasteStatus) => ["accepted", "pickup_scheduled", "picked_up", "received_by_recycler", "processing", "recycled"].includes(s),
    done: (s: EwasteStatus) => ["completed", "cancelled"].includes(s),
  };
  const items = data?.items.filter((r) => groups[tab](r.status)) ?? [];

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-10 sm:px-6">
      <div>
        <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">Collection requests</h1>
        <p className="mt-1 text-muted-foreground">Requests from people who chose your organization. Distances are straight-line.</p>
      </div>
      <div role="tablist" aria-label="Filter" className="inline-flex rounded-lg border bg-card p-1">
        {(["new", "active", "done"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={cn("rounded-md px-3 py-1.5 text-sm", tab === t ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>
            {t === "new" ? `New${data ? ` (${data.items.filter((r) => groups.new(r.status)).length})` : ""}` : t === "active" ? "In progress" : "Finished"}
          </button>
        ))}
      </div>
      {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data && items.length === 0 && <EmptyState icon={Recycle} title={tab === "new" ? "No new requests" : "Nothing here"}>New requests appear when someone nearby chooses you.</EmptyState>}
      <div className="space-y-3">{items.map((r) => <RequestCard key={r.id} r={r} />)}</div>
    </div>
  );
}

// --- Detail --------------------------------------------------------------------------------------
function Progress({ status }: { status: EwasteStatus }) {
  const index = EWASTE_PROGRESS.indexOf(status);
  if (index < 0) return null;
  return (
    <ol className="grid grid-cols-9 gap-1" aria-label="Progress">
      {EWASTE_PROGRESS.map((s, i) => (
        <li key={s}>
          <span className={cn("block h-1.5 rounded-full", i <= index ? "bg-forest-700" : "bg-border")} />
          <span className="sr-only">{EWASTE_STATUS[s].label}{i <= index ? " (done)" : ""}</span>
        </li>
      ))}
    </ol>
  );
}

function ChooseRecycler({ r }: { r: EwasteRequest }) {
  const action = useEwasteAction(r.id);
  const { data, isPending } = useQuery({
    queryKey: ["ewaste", "matches", r.id],
    queryFn: async () => (await api.get<RecyclerMatch[]>(`/ewaste/requests/${r.id}/matches`)).data,
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base"><Sparkles className="size-4 text-forest-700" aria-hidden="true" /> Choose a recycler</CardTitle>
        <CardDescription>Verified recyclers near you, ranked by distance, the items they accept and their current workload.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {action.isError && <FormAlert>{errorMessage(action.error)}</FormAlert>}
        {isPending && <p className="text-sm text-muted-foreground" role="status">Finding recyclers…</p>}
        {data?.length === 0 && <p className="text-sm text-muted-foreground">No verified recyclers cover this area yet. Your request is saved; check back soon.</p>}
        {data?.map((m) => (
          <div key={m.organization_id} className={cn("rounded-md border p-3", !m.eligible && "opacity-70")}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="flex flex-wrap items-center gap-x-2 font-medium">{m.name} <span className="font-normal text-muted-foreground">· {m.city}</span>
                <RatingBadge rating={m.rating} subject={{ kind: "organization", id: m.organization_id }} />
              </p>
              {m.eligible ? (
                <Button size="sm" disabled={action.isPending} onClick={() => action.mutate({ path: `/ewaste/requests/${r.id}/recycler`, body: { organization_id: m.organization_id } })}>
                  Choose
                </Button>
              ) : (
                <Badge variant="outline">Not a match</Badge>
              )}
            </div>
            <p className="mt-1 text-sm text-muted-foreground">{m.reasons.join(" · ")}</p>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function RecyclerActions({ r }: { r: EwasteRequest }) {
  const action = useEwasteAction(r.id);
  const [reason, setReason] = useState("");
  const [declining, setDeclining] = useState(false);
  const [when, setWhen] = useState(() => {
    const d = new Date(Math.max(Date.now() + 2 * 3600_000, new Date(r.preferred_from).getTime()));
    const p = (n: number) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  });
  const [collector, setCollector] = useState(r.pickup?.collector_name ?? "");
  const [phone, setPhone] = useState(r.pickup?.collector_phone ?? "");
  const [scheduleError, setScheduleError] = useState<string | undefined>();
  const [weightError, setWeightError] = useState<string | undefined>();
  const [weight, setWeight] = useState(r.estimated_weight_kg != null ? String(r.estimated_weight_kg) : "");
  const run = (path: string, body?: unknown) => action.mutate({ path: `/ewaste/requests/${r.id}/${path}`, body });

  return (
    <div className="space-y-4">
      {action.isError && <FormAlert>{errorMessage(action.error)}</FormAlert>}
      {r.status === "matched" && (
        declining ? (
          <div className="space-y-2">
            <Input aria-label="Reason (shown to the requester)" placeholder="Reason (shown to the requester)" value={reason} onChange={(e) => setReason(e.target.value)} />
            <div className="flex gap-2">
              <Button className="bg-red-700 hover:bg-red-800" disabled={action.isPending} onClick={() => run("reject", { reason: reason.trim() || null })}>Decline</Button>
              <Button variant="ghost" onClick={() => setDeclining(false)}>Back</Button>
            </div>
          </div>
        ) : (
          <div className="flex gap-2">
            <Button disabled={action.isPending} onClick={() => run("accept")}><Check aria-hidden="true" /> Accept</Button>
            <Button variant="outline" onClick={() => setDeclining(true)}>Decline…</Button>
          </div>
        )
      )}
      {(r.status === "accepted" || r.status === "pickup_scheduled") && (
        <form className="space-y-3 rounded-md border p-3" onSubmit={(e) => {
          e.preventDefault();
          const at = new Date(when);
          const err = !when || Number.isNaN(at.getTime()) ? "Choose the pickup time." : at.getTime() < Date.now() - 5 * 60_000 ? "The pickup time can't be in the past." : phoneError(phone);
          setScheduleError(err);
          if (!err) run("schedule", { scheduled_for: at.toISOString(), collector_name: collector.trim() || null, collector_phone: phone.trim() || null });
        }}>
          <p className="text-sm font-medium">{r.status === "pickup_scheduled" ? "Reschedule pickup" : "Schedule pickup"}</p>
          <p className="text-xs text-muted-foreground">Requester is available {formatDateTime(r.preferred_from)} – {formatDateTime(r.preferred_to)}</p>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1"><Label htmlFor="sch-when">Pickup time</Label><Input id="sch-when" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} /></div>
            <div className="space-y-1"><Label htmlFor="sch-name">Collector name</Label><Input id="sch-name" maxLength={100} value={collector} onChange={(e) => setCollector(e.target.value)} /></div>
            <div className="space-y-1"><Label htmlFor="sch-phone">Collector phone</Label><Input id="sch-phone" type="tel" inputMode="tel" maxLength={PHONE_MAX_LENGTH} placeholder="98765 43210" value={phone} onChange={(e) => setPhone(cleanPhoneInput(e.target.value))} /></div>
          </div>
          {scheduleError && <p className="text-sm text-destructive" role="alert">{scheduleError}</p>}
          <Button type="submit" size="sm" disabled={action.isPending}>Save schedule</Button>
        </form>
      )}
      {r.status === "pickup_scheduled" && <Button disabled={action.isPending} onClick={() => run("picked-up")}>Mark picked up</Button>}
      {r.status === "picked_up" && (
        <form noValidate className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
          e.preventDefault();
          const err = numberError(weight, { min: 0, minExclusive: true, max: 100_000, label: "the weight received" });
          setWeightError(err);
          if (!err) run("received", { received_weight_kg: Number(weight) });
        }}>
          <div className="space-y-1"><Label htmlFor="rcv-wt">Weight received (kg)</Label><Input id="rcv-wt" type="number" min={0} max={100000} step="any" value={weight} onChange={(e) => setWeight(e.target.value)} required /></div>
          {weightError && <p className="w-full text-sm text-destructive" role="alert">{weightError}</p>}
          <Button type="submit" disabled={action.isPending || weight.trim() === ""}>Record receipt</Button>
        </form>
      )}
      {r.status === "received_by_recycler" && <Button disabled={action.isPending} onClick={() => run("processing")}>Start processing</Button>}
      {r.status === "processing" && <Button disabled={action.isPending} onClick={() => run("recycled")}>Mark recycled</Button>}
      {r.status === "recycled" && <Button disabled={action.isPending} onClick={() => run("complete")}><Check aria-hidden="true" /> Complete</Button>}
    </div>
  );
}

function CitizenCancel({ r }: { r: EwasteRequest }) {
  const action = useEwasteAction(r.id);
  const [open, setOpen] = useState(false);
  if (!["user_confirmed", "matched", "rejected", "accepted", "pickup_scheduled"].includes(r.status)) return null;
  return open ? (
    <div className="flex flex-wrap gap-2">
      {action.isError && <FormAlert>{errorMessage(action.error)}</FormAlert>}
      <Button className="bg-red-700 hover:bg-red-800" disabled={action.isPending} onClick={() => action.mutate({ path: `/ewaste/requests/${r.id}/cancel` })}>Cancel request</Button>
      <Button variant="ghost" onClick={() => setOpen(false)}>Keep it</Button>
    </div>
  ) : (
    <Button variant="outline" onClick={() => setOpen(true)}>Cancel request…</Button>
  );
}

function PartyCard({ title, p, rating }: { title: string; p: NonNullable<EwasteRequest["recycler"]>; rating: ReactNode }) {
  return (
    <div className="rounded-md border p-3">
      <p className="text-xs text-muted-foreground">{title}</p>
      <p className="flex flex-wrap items-center gap-x-2 font-medium">{p.name} {rating}</p>
      {p.phone && <a className="text-primary underline" href={`tel:${p.phone.replace(/\s/g, "")}`}>{p.phone}</a>}
    </div>
  );
}

export function EwasteRequestDetailPage() {
  const { id = "" } = useParams();
  const { data: r, isPending, error } = useEwasteRequest(id);
  if (isPending) return <p className="flex items-center justify-center gap-2 py-20 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>;
  if (error || !r) return <div className="mx-auto max-w-xl px-4 py-16"><FormAlert>{errorMessage(error)}</FormAlert></div>;
  const exact = r.location;

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <Link to={r.viewer_role === "recycler" ? "/ewaste/recycler" : "/ewaste/requests"} className="text-sm text-primary hover:underline">← Back</Link>
      <div className="mt-3 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">E-waste collection</h1>
          <p className="mt-1 text-muted-foreground">{r.total_items} item{r.total_items === 1 ? "" : "s"}{r.estimated_weight_kg != null && ` · ~${r.estimated_weight_kg} kg`} · {r.city}</p>
        </div>
        <EwasteStatusBadge status={r.status} />
      </div>
      <div className="mt-5"><Progress status={r.status} /></div>
      {r.status_note && <p className="mt-4 rounded-md bg-muted p-3 text-sm">{r.status_note}</p>}

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-6">
          {r.viewer_role === "citizen" && (r.status === "user_confirmed" || r.status === "rejected") && <ChooseRecycler r={r} />}
          <Card>
            <CardHeader><CardTitle className="text-base">Items</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              {r.items.map((it) => (
                <div key={it.id} className="flex gap-3 rounded-md border p-3">
                  {it.photo_url ? <img src={it.photo_url} alt="" className="size-16 shrink-0 rounded object-cover" /> : <span className="flex size-16 shrink-0 items-center justify-center rounded bg-muted"><Cpu className="size-6 text-muted-foreground" aria-hidden="true" /></span>}
                  <div className="text-sm">
                    <p className="font-medium">{it.quantity} × {it.confirmed_label}</p>
                    <p className="text-muted-foreground">
                      {CONDITIONS.find((c) => c.value === it.condition)?.label}
                      {it.approx_weight_kg != null && ` · ~${it.approx_weight_kg} kg each`}
                      {it.description && ` · ${it.description}`}
                    </p>
                    {it.ai_predicted_label && (
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        Photo suggestion: {it.ai_predicted_label}
                        {it.ai_confidence != null && ` (${Math.round(it.ai_confidence * 100)}% model estimate)`}
                        {it.ai_agreed === false && " · corrected by the requester"}
                      </p>
                    )}
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base"><MapPin className="size-4" aria-hidden="true" /> Pickup</CardTitle>
              <CardDescription>
                {exact ? [exact.address_line, exact.city, exact.postal_code].filter(Boolean).join(", ") : `${r.city}, approximate area (exact address shown after you accept)`}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <MapView className="h-56" points={[{ id: r.id, lat: exact?.latitude ?? r.approx_latitude, lng: exact?.longitude ?? r.approx_longitude, label: "Pickup", approximate: !exact }]} />
              {exact && r.viewer_role === "recycler" && (
                <a className="inline-block text-primary underline" target="_blank" rel="noopener noreferrer"
                  href={`https://www.openstreetmap.org/directions?route=%3B${exact.latitude}%2C${exact.longitude}`}>
                  Get directions (OpenStreetMap)
                </a>
              )}
              <p><span className="text-muted-foreground">Available:</span> {formatDateTime(r.preferred_from)} – {formatDateTime(r.preferred_to)}</p>
              {r.notes && <p><span className="text-muted-foreground">Notes:</span> {r.notes}</p>}
              {r.pickup && (
                <p><span className="text-muted-foreground">Scheduled:</span> {formatDateTime(r.pickup.scheduled_for)}
                  {r.pickup.collector_name && ` · ${r.pickup.collector_name}`}
                  {r.pickup.collector_phone && <> · <a className="text-primary underline" href={`tel:${r.pickup.collector_phone.replace(/\s/g, "")}`}>{r.pickup.collector_phone}</a></>}
                </p>
              )}
              {r.received_weight_kg != null && <p><span className="text-muted-foreground">Weight received:</span> {r.received_weight_kg} kg</p>}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle className="text-base">Actions</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              <EwasteNextStep status={r.status} viewer={r.viewer_role} />
              {r.viewer_role === "recycler" && <RecyclerActions r={r} />}
              {r.viewer_role === "citizen" && <CitizenCancel r={r} />}
              {r.viewer_role === "admin" && <p className="text-xs text-muted-foreground">You're viewing as an administrator. Only the requester and the recycler can change this request.</p>}
            </CardContent>
          </Card>
          {(r.recycler || r.citizen) && (
            <Card>
              <CardHeader><CardTitle className="text-base">Contact</CardTitle></CardHeader>
              <CardContent className="space-y-1 text-sm">
                {r.recycler && <PartyCard title="Recycler" p={r.recycler}
                  rating={r.recycler_id ? <RatingBadge rating={r.recycler_rating} subject={{ kind: "organization", id: r.recycler_id }} /> : null} />}
                {r.citizen && <PartyCard title="Requester" p={r.citizen}
                  rating={r.citizen_id ? <RatingBadge rating={r.citizen_rating} subject={{ kind: "user", id: r.citizen_id, context: "ewaste" }} /> : null} />}
              </CardContent>
            </Card>
          )}
          {r.status === "completed" && (r.viewer_role === "citizen" || r.viewer_role === "recycler" || r.viewer_role === "admin") && <EwasteReviews requestId={r.id} />}
          {r.timeline && (
            <Card>
              <CardHeader><CardTitle className="text-base">History</CardTitle></CardHeader>
              <CardContent>
                <ol className="space-y-2 border-l pl-4 text-sm">
                  {r.timeline.map((e, i) => (
                    <li key={i} className="relative">
                      <span className="absolute -left-[21px] top-1.5 size-2 rounded-full bg-forest-700" aria-hidden="true" />
                      <span className="font-medium">{EWASTE_TIMELINE[e.action] ?? e.action}</span>
                      {e.by && <span> by {e.by}</span>}
                      <span className="text-muted-foreground"> · {formatDateTime(e.at)}</span>
                      {e.note && <p className="text-muted-foreground">{e.note}</p>}
                    </li>
                  ))}
                </ol>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
