import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Loader2, MapPin, Phone } from "lucide-react";
import { useState } from "react";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { labelFor, useOptions } from "@/features/onboarding/options";
import { VerificationBadge } from "@/features/onboarding/VerificationBadge";
import { api, errorMessage } from "@/services/api";
import type { Organization, VerificationStatus } from "@/types/auth";
import { cn } from "@/utils/cn";

interface AdminOrganization extends Organization {
  owner_email: string;
  owner_name: string;
}

const KIND = { ngo: "NGO", recycler: "Recycler", food_business: "Food business" } as const;
const TABS: { status: VerificationStatus; label: string }[] = [
  { status: "pending", label: "Pending" },
  { status: "verified", label: "Verified" },
  { status: "rejected", label: "Not approved" },
];

function OrgReview({ org }: { org: AdminOrganization }) {
  const qc = useQueryClient();
  const { data: options } = useOptions();
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState("");
  const decide = useMutation({
    mutationFn: (body: { decision: VerificationStatus; note?: string }) => api.post(`/admin/organizations/${org.id}/decision`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "organizations"] }),
  });
  const loc = org.location;
  const categories =
    org.kind === "ngo"
      ? org.accepted_food_categories?.map((c) => labelFor(options?.food_categories, c))
      : org.accepted_ewaste_categories?.map((c) => labelFor(options?.ewaste_categories, c));

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardDescription>{KIND[org.kind]}{org.business_type ? ` · ${labelFor(options?.donor_types, org.business_type)}` : ""}</CardDescription>
            <CardTitle className="mt-1 text-lg">{org.name}</CardTitle>
          </div>
          <VerificationBadge status={org.verification_status} />
        </div>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
          <div><dt className="text-muted-foreground">Registration / licence</dt><dd className="font-medium">{org.registration_number || "—"}</dd></div>
          <div><dt className="text-muted-foreground">Submitted by</dt><dd className="font-medium">{org.owner_name || "—"} ({org.owner_email})</dd></div>
          <div className="flex gap-1.5"><MapPin className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            <span>{[loc.address_line, loc.city, loc.region, loc.postal_code, loc.country].filter(Boolean).join(", ")}</span></div>
          {(org.contact_phone || org.contact_email) && (
            <div className="flex gap-1.5"><Phone className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              <span>{[org.contact_phone, org.contact_email].filter(Boolean).join(" · ")}</span></div>
          )}
          {org.service_radius_km != null && <div><dt className="text-muted-foreground">Service radius</dt><dd>{org.service_radius_km} km</dd></div>}
          {org.daily_meal_capacity != null && <div><dt className="text-muted-foreground">Capacity</dt><dd>{org.daily_meal_capacity} meals/day</dd></div>}
          {org.monthly_capacity_kg != null && <div><dt className="text-muted-foreground">Capacity</dt><dd>{org.monthly_capacity_kg} kg/month</dd></div>}
          {org.website && <div><dt className="text-muted-foreground">Website</dt><dd><a href={org.website} target="_blank" rel="noopener noreferrer" className="text-primary underline">{org.website}</a></dd></div>}
        </dl>
        {categories?.length ? <p><span className="text-muted-foreground">Accepts: </span>{categories.join(", ")}</p> : null}
        {org.description && <p className="text-muted-foreground">{org.description}</p>}
        {org.verification_note && <p className="rounded-md bg-muted p-2">Note: {org.verification_note}</p>}

        {decide.isError && <FormAlert>{errorMessage(decide.error)}</FormAlert>}
        {rejecting ? (
          <div className="space-y-2">
            <label htmlFor={`note-${org.id}`} className="text-sm font-medium">Reason (shown to the organization)</label>
            <textarea id={`note-${org.id}`} rows={2} value={note} onChange={(e) => setNote(e.target.value)}
              className="w-full rounded-md border border-input bg-card px-3 py-2 text-sm" placeholder="e.g. Registration number not found in the public register." />
            <div className="flex gap-2">
              <Button variant="default" className="bg-red-700 hover:bg-red-800" disabled={decide.isPending || !note.trim()}
                onClick={() => decide.mutate({ decision: "rejected", note: note.trim() })}>
                {decide.isPending && <Loader2 className="animate-spin" aria-hidden="true" />} Confirm rejection
              </Button>
              <Button variant="ghost" onClick={() => setRejecting(false)}>Cancel</Button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {org.verification_status !== "verified" && (
              <Button disabled={decide.isPending} onClick={() => decide.mutate({ decision: "verified" })}>
                {decide.isPending && <Loader2 className="animate-spin" aria-hidden="true" />} Verify
              </Button>
            )}
            {org.verification_status !== "rejected" && (
              <Button variant="outline" onClick={() => setRejecting(true)}>Reject…</Button>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function AdminVerificationsPage() {
  const [status, setStatus] = useState<VerificationStatus>("pending");
  const { data, isPending, error } = useQuery({
    queryKey: ["admin", "organizations", status],
    queryFn: async () => (await api.get<{ items: AdminOrganization[]; total: number }>("/admin/organizations", { params: { status } })).data,
  });

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
      <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">Partner verification</h1>
      <p className="mt-1 text-muted-foreground">Check each organization's registration before approving it. Verified partners can use partner features.</p>

      <div role="tablist" aria-label="Verification status" className="mt-6 inline-flex rounded-lg border bg-card p-1">
        {TABS.map((t) => (
          <button key={t.status} role="tab" aria-selected={status === t.status} onClick={() => setStatus(t.status)}
            className={cn("rounded-md px-3 py-1.5 text-sm", status === t.status ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>
            {t.label}
          </button>
        ))}
      </div>

      <div className="mt-6 space-y-4">
        {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
        {error && <FormAlert>{errorMessage(error)}</FormAlert>}
        {data && data.items.length === 0 && (
          <div className="rounded-lg border border-dashed p-10 text-center text-muted-foreground">
            <Building2 className="mx-auto size-8" aria-hidden="true" />
            <p className="mt-2">No {TABS.find((t) => t.status === status)!.label.toLowerCase()} organizations.</p>
          </div>
        )}
        {data?.items.map((org) => <OrgReview key={org.id} org={org} />)}
      </div>
    </div>
  );
}
