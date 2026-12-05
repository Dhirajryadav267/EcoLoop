import { Check, Loader2, MapPin, Phone, Sparkles, Truck, UserRound, UtensilsCrossed } from "lucide-react";
import { FoodNextStep } from "@/components/NextStep";
import { DonationReviews, RatingBadge } from "@/features/reviews/Reviews";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { MapView } from "@/components/MapView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/features/auth/AuthProvider";
import { useDonation, useDonationAction, useMatches, useVolunteers } from "@/features/food/api";
import { DonationStatusBadge } from "@/features/food/components";
import { DIETS, formatDateTime, formatQuantity, labelOf, PROGRESS, relative, REQUEST_STATUS, STORAGE, TIMELINE } from "@/features/food/labels";
import type { Donation, Party } from "@/features/food/types";
import { labelFor, useOptions } from "@/features/onboarding/options";
import { errorMessage } from "@/services/api";
import { cn } from "@/utils/cn";

function Progress({ status }: { status: Donation["status"] }) {
  const index = PROGRESS.indexOf(status);
  if (index < 0) return null;
  const labels = ["Listed", "Requested", "Accepted", "Assigned", "Picked up", "Delivered", "Completed"];
  return (
    <ol className="grid grid-cols-7 gap-1" aria-label="Progress">
      {labels.map((label, i) => (
        <li key={label} className="text-center">
          <span className={cn("block h-1.5 rounded-full", i <= index ? "bg-forest-700" : "bg-border")} />
          <span className={cn("mt-1 hidden text-[11px] sm:block", i <= index ? "text-forest-800" : "text-muted-foreground")}>{label}</span>
          <span className="sr-only">{label}{i <= index ? " (done)" : ""}</span>
        </li>
      ))}
    </ol>
  );
}

function Contact({ title, party }: { title: string; party: Party | null }) {
  if (!party) return null;
  return (
    <div className="rounded-md border p-3 text-sm">
      <p className="text-xs text-muted-foreground">{title}</p>
      <p className="font-medium">{party.name}</p>
      {party.phone && (
        <a href={`tel:${party.phone.replace(/\s/g, "")}`} className="inline-flex items-center gap-1 text-primary underline">
          <Phone className="size-3.5" aria-hidden="true" /> {party.phone}
        </a>
      )}
      {party.email && <p className="text-muted-foreground">{party.email}</p>}
    </div>
  );
}

/** Button that asks for confirmation inline (no browser dialogs). */
function ConfirmButton({ label, confirmLabel, onConfirm, busy, withReason, variant = "outline" }: {
  label: string;
  confirmLabel: string;
  onConfirm: (reason: string) => void;
  busy: boolean;
  withReason?: string;
  variant?: "outline" | "default";
}) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (!open) return <Button variant={variant} onClick={() => setOpen(true)}>{label}</Button>;
  return (
    <div className="w-full space-y-2 rounded-md border p-3">
      {withReason && <Input aria-label={withReason} placeholder={withReason} value={reason} onChange={(e) => setReason(e.target.value)} />}
      <div className="flex gap-2">
        <Button className="bg-red-700 hover:bg-red-800" disabled={busy} onClick={() => onConfirm(reason.trim())}>
          {busy && <Loader2 className="animate-spin" aria-hidden="true" />} {confirmLabel}
        </Button>
        <Button variant="ghost" onClick={() => setOpen(false)}>Keep it</Button>
      </div>
    </div>
  );
}

function DonorPanel({ d }: { d: Donation }) {
  const action = useDonationAction(d.id);
  const matches = useMatches(d.id, d.status === "available" || d.status === "requested");
  const pending = d.requests?.filter((r) => r.status === "pending") ?? [];
  const run = (path: string, body?: unknown) => action.mutate({ path, body });

  return (
    <div className="space-y-4">
      {action.isError && <FormAlert>{errorMessage(action.error)}</FormAlert>}
      <div className="flex flex-wrap gap-2">
        {d.status === "draft" && <Button onClick={() => run(`/food/donations/${d.id}/publish`)} disabled={action.isPending}>Publish</Button>}
        {(d.status === "draft" || d.status === "available") && (
          <Button asChild variant="outline"><Link to={`/food/donations/${d.id}/edit`}>Edit</Link></Button>
        )}
        {d.status === "pickup_assigned" && (
          <Button variant="outline" onClick={() => run(`/food/donations/${d.id}/picked-up`)} disabled={action.isPending}>
            <Check aria-hidden="true" /> Confirm it was collected
          </Button>
        )}
        {["draft", "available", "requested", "accepted", "pickup_assigned"].includes(d.status) && (
          <ConfirmButton label="Cancel donation" confirmLabel="Cancel donation" busy={action.isPending}
            withReason="Reason (optional, shown to NGOs)" onConfirm={(reason) => run(`/food/donations/${d.id}/cancel`, { reason: reason || null })} />
        )}
      </div>

      {pending.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Requests ({pending.length})</CardTitle>
            <CardDescription>Accept one. The others are declined automatically.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {pending.map((r) => (
              <div key={r.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-3">
                <div>
                  <p className="flex flex-wrap items-center gap-x-2 font-medium">{r.ngo_name} <RatingBadge rating={r.ngo_rating} subject={{ kind: "organization", id: r.ngo_id }} /></p>
                  <p className="text-sm text-muted-foreground">{r.ngo_city}{r.ngo_distance_km != null && ` · ${r.ngo_distance_km} km away`} · requested {relative(r.created_at)}</p>
                  {r.message && <p className="mt-1 text-sm">“{r.message}”</p>}
                </div>
                <div className="flex gap-2">
                  <Button size="sm" disabled={action.isPending} onClick={() => run(`/food/requests/${r.id}/accept`)}>Accept</Button>
                  <Button size="sm" variant="outline" disabled={action.isPending} onClick={() => run(`/food/requests/${r.id}/reject`)}>Decline</Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {matches.data && matches.data.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base"><Sparkles className="size-4 text-forest-700" aria-hidden="true" /> Good matches nearby</CardTitle>
            <CardDescription>Verified NGOs ranked by distance, capacity and current workload. They can find and request your listing.</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="divide-y">
              {matches.data.map((m) => (
                <li key={m.organization_id} className="py-2.5">
                  <p className="font-medium">{m.name} {m.has_requested && <Badge variant="warning" className="ml-1">Requested</Badge>}</p>
                  <p className="text-sm text-muted-foreground">{m.reasons.join(" · ")}</p>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      {matches.data && matches.data.length === 0 && (d.status === "available" || d.status === "requested") && (
        <p className="text-sm text-muted-foreground">No verified NGO covers this location for this category yet. It stays listed until the pickup deadline.</p>
      )}
    </div>
  );
}

function NgoPanel({ d }: { d: Donation }) {
  const action = useDonationAction(d.id);
  const [message, setMessage] = useState("");
  const isAccepted = d.my_request?.status === "accepted";
  const volunteers = useVolunteers(d.id, isAccepted && (d.status === "accepted" || d.status === "pickup_assigned"));
  const { data: options } = useOptions();
  const run = (path: string, body?: unknown) => action.mutate({ path, body });

  return (
    <div className="space-y-4">
      {action.isError && <FormAlert>{errorMessage(action.error)}</FormAlert>}
      {d.my_request && d.my_request.status !== "withdrawn" && (
        <p className="text-sm">
          Your request: <strong>{REQUEST_STATUS[d.my_request.status]}</strong>
          {d.my_request.decision_note && <span className="text-muted-foreground"> · {d.my_request.decision_note}</span>}
        </p>
      )}

      {d.can_request && (
        <div className="space-y-2">
          <Input aria-label="Message to the donor (optional)" placeholder="Message to the donor (optional), e.g. when you can collect" value={message} onChange={(e) => setMessage(e.target.value)} maxLength={500} />
          <Button disabled={action.isPending} onClick={() => run(`/food/donations/${d.id}/requests`, { message: message.trim() || null })}>
            {action.isPending && <Loader2 className="animate-spin" aria-hidden="true" />} Request this donation
          </Button>
        </div>
      )}

      {isAccepted && (d.status === "accepted" || d.status === "pickup_assigned") && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base"><Truck className="size-4" aria-hidden="true" /> Who will collect it?</CardTitle>
            <CardDescription>Assign your own team, or a volunteer near the pickup point.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            <Button size="sm" variant="outline" disabled={action.isPending} onClick={() => run(`/food/donations/${d.id}/pickup`, {})}>
              <UserRound aria-hidden="true" /> Our team will collect it
            </Button>
            {volunteers.data?.length === 0 && <p className="text-sm text-muted-foreground">No volunteers cover this location right now.</p>}
            {volunteers.data?.map((v) => (
              <div key={v.user_id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-2.5 text-sm">
                <span>
                  <strong>{v.name}</strong> · {v.distance_km} km · {labelFor(options?.vehicle_types, v.vehicle_type)}
                  {!v.available_today && <span className="text-muted-foreground"> · usually not available today</span>}
                </span>
                <Button size="sm" disabled={action.isPending} onClick={() => run(`/food/donations/${d.id}/pickup`, { assignee_user_id: v.user_id })}>Assign</Button>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {isAccepted && (
        <div className="flex flex-wrap gap-2">
          {d.status === "pickup_assigned" && <Button onClick={() => run(`/food/donations/${d.id}/picked-up`)} disabled={action.isPending}>Mark picked up</Button>}
          {d.status === "picked_up" && <Button onClick={() => run(`/food/donations/${d.id}/delivered`)} disabled={action.isPending}>Mark delivered</Button>}
          {d.status === "delivered" && <Button onClick={() => run(`/food/donations/${d.id}/complete`)} disabled={action.isPending}><Check aria-hidden="true" /> Confirm received</Button>}
        </div>
      )}

      {d.my_request && (d.my_request.status === "pending" || (isAccepted && (d.status === "accepted" || d.status === "pickup_assigned"))) && (
        <ConfirmButton label="Withdraw request" confirmLabel="Withdraw" busy={action.isPending}
          onConfirm={() => run(`/food/requests/${d.my_request!.id}/withdraw`)} />
      )}
    </div>
  );
}

function CollectorPanel({ d }: { d: Donation }) {
  const action = useDonationAction(d.id);
  const run = (path: string) => action.mutate({ path });
  return (
    <div className="space-y-3">
      {action.isError && <FormAlert>{errorMessage(action.error)}</FormAlert>}
      <div className="flex flex-wrap gap-2">
        {d.status === "pickup_assigned" && <Button onClick={() => run(`/food/donations/${d.id}/picked-up`)} disabled={action.isPending}>I've picked it up</Button>}
        {d.status === "picked_up" && <Button onClick={() => run(`/food/donations/${d.id}/delivered`)} disabled={action.isPending}>I've delivered it</Button>}
        {d.status === "pickup_assigned" && (
          <ConfirmButton label="I can't do this pickup" confirmLabel="Hand it back" busy={action.isPending} onConfirm={() => run(`/food/donations/${d.id}/pickup/decline`)} />
        )}
      </div>
    </div>
  );
}

function AdminPanel({ d }: { d: Donation }) {
  const action = useDonationAction(d.id);
  if (["completed", "cancelled", "expired", "rejected"].includes(d.status)) return null;
  return (
    <div className="space-y-2">
      {action.isError && <FormAlert>{errorMessage(action.error)}</FormAlert>}
      <ConfirmButton label="Remove listing (admin)" confirmLabel="Remove" busy={action.isPending} withReason="Reason (required, shown to the donor)"
        onConfirm={(reason) => action.mutate({ path: `/admin/food/donations/${d.id}/remove`, body: { reason } })} />
    </div>
  );
}

export function DonationDetailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const { data: d, isPending, error } = useDonation(id);

  if (isPending) return <p className="flex items-center justify-center gap-2 py-20 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>;
  if (error || !d) return <div className="mx-auto max-w-xl px-4 py-16"><FormAlert>{errorMessage(error)}</FormAlert></div>;

  const isNgoViewer = (user?.organizations.some((o) => o.kind === "ngo") ?? false) && d.viewer_role !== "donor";
  const exact = d.location;
  const facts: [string, string][] = [
    ["Quantity", formatQuantity(d.quantity, d.quantity_unit)],
    ["Category", d.category_label],
    ["Diet", labelOf(DIETS, d.diet)],
    ["Prepared", formatDateTime(d.prepared_at)],
    ["Stored", labelOf(STORAGE, d.storage_method) + (d.storage_temperature_c != null ? ` · ${d.storage_temperature_c} °C` : "")],
    ["Pickup by", `${formatDateTime(d.pickup_deadline)} (${relative(d.pickup_deadline)})`],
  ];
  if (d.safe_until) facts.push(["Safe until (donor's statement)", formatDateTime(d.safe_until)]);

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <Link to={d.viewer_role === "donor" ? "/food/donations" : isNgoViewer ? "/food/discover" : "/dashboard"} className="text-sm text-primary hover:underline">← Back</Link>
      <div className="mt-3 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">{d.title}</h1>
          <p className="mt-1 text-muted-foreground">{d.donor_organization ?? d.donor_name} · {d.city}{d.distance_km != null && ` · ${d.distance_km} km away (straight line)`}</p>
          {d.viewer_role !== "donor" && d.donor_id && (
            <p className="mt-1 flex items-center gap-2 text-sm text-muted-foreground">Donor rating <RatingBadge rating={d.donor_rating} subject={{ kind: "user", id: d.donor_id, context: "food" }} /></p>
          )}
        </div>
        <DonationStatusBadge status={d.status} />
      </div>
      <div className="mt-5"><Progress status={d.status} /></div>
      {d.status_note && ["cancelled", "expired", "rejected"].includes(d.status) && <p className="mt-4 rounded-md bg-muted p-3 text-sm">{d.status_note}</p>}

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-6">
          <Card>
            <CardContent className="grid gap-5 pt-6 sm:grid-cols-[auto_1fr]">
              {d.photo_url ? (
                <img src={d.photo_url} alt={d.title} className="h-44 w-full rounded-lg object-cover sm:w-56" />
              ) : (
                <span className="flex h-44 w-full items-center justify-center rounded-lg bg-forest-50 text-forest-700 sm:w-56"><UtensilsCrossed className="size-10" aria-hidden="true" /></span>
              )}
              <dl className="grid content-start gap-2 text-sm">
                {facts.map(([k, v]) => (
                  <div key={k} className="grid grid-cols-[8.5rem_1fr] gap-2"><dt className="text-muted-foreground">{k}</dt><dd className="font-medium">{v}</dd></div>
                ))}
              </dl>
              {d.description && <p className="text-sm sm:col-span-2">{d.description}</p>}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base"><MapPin className="size-4" aria-hidden="true" /> Pickup location</CardTitle>
              <CardDescription>
                {exact ? [exact.address_line, exact.city, exact.postal_code].filter(Boolean).join(", ") : `${d.city}, approximate area. The exact address is shared once the donor accepts your request.`}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <MapView className="h-64" points={[{ id: d.id, lat: exact?.latitude ?? d.approx_latitude, lng: exact?.longitude ?? d.approx_longitude, label: d.title, approximate: !exact }]} />
              {exact && (
                <a className="mt-2 inline-block text-sm text-primary underline" target="_blank" rel="noopener noreferrer"
                  href={`https://www.openstreetmap.org/?mlat=${exact.latitude}&mlon=${exact.longitude}#map=18/${exact.latitude}/${exact.longitude}`}>
                  Open in OpenStreetMap
                </a>
              )}
              {exact && d.viewer_role !== "donor" && (
                <a className="ml-4 mt-2 inline-block text-sm text-primary underline" target="_blank" rel="noopener noreferrer"
                  href={`https://www.openstreetmap.org/directions?route=%3B${exact.latitude}%2C${exact.longitude}`}>
                  Get directions
                </a>
              )}
              {d.pickup_notes && <p className="mt-2 text-sm"><span className="text-muted-foreground">Instructions:</span> {d.pickup_notes}</p>}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle className="text-base">Actions</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <FoodNextStep status={d.status} viewer={d.viewer_role === "admin" ? "admin"
                : isNgoViewer && d.viewer_role !== "collector" && (d.accepted_ngo || d.status === "available") ? "ngo"
                : isNgoViewer ? "other_ngo" : d.viewer_role} />
              {d.viewer_role === "donor" && <DonorPanel d={d} />}
              {d.viewer_role === "collector" && <CollectorPanel d={d} />}
              {isNgoViewer && d.viewer_role !== "collector" && <NgoPanel d={d} />}
              {d.viewer_role === "admin" && <AdminPanel d={d} />}
              {d.viewer_role === "public" && !isNgoViewer && <p className="text-sm text-muted-foreground">Only verified NGOs can request donations.</p>}
            </CardContent>
          </Card>

          {(d.donor_contact || d.accepted_ngo || d.pickup) && (
            <Card>
              <CardHeader><CardTitle className="text-base">Contacts</CardTitle></CardHeader>
              <CardContent className="space-y-2">
                <Contact title="Donor" party={d.donor_contact} />
                {d.viewer_role !== "ngo" && <Contact title="Receiving NGO" party={d.accepted_ngo} />}
                {d.pickup?.assignee_name && (
                  <Contact title={d.pickup.assignee_is_ngo_team ? "Collecting (NGO team)" : "Collecting volunteer"}
                    party={{ name: d.pickup.assignee_name, phone: d.pickup.assignee_phone, email: null }} />
                )}
              </CardContent>
            </Card>
          )}

          {d.status === "completed" && <DonationReviews donationId={d.id} />}

          {d.timeline && d.timeline.length > 0 && (
            <Card>
              <CardHeader><CardTitle className="text-base">History</CardTitle></CardHeader>
              <CardContent>
                <ol className="space-y-2 border-l pl-4 text-sm">
                  {d.timeline.map((e, i) => (
                    <li key={i} className="relative">
                      <span className="absolute -left-[21px] top-1.5 size-2 rounded-full bg-forest-700" aria-hidden="true" />
                      <span className="font-medium">{TIMELINE[e.action] ?? e.action}</span>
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
