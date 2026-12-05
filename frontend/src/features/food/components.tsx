import { Clock, MapPin, UtensilsCrossed } from "lucide-react";
import { RatingBadge } from "@/features/reviews/Reviews";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { formatQuantity, labelOf, relative, STATUS, DIETS } from "@/features/food/labels";
import type { Donation, DonationStatus } from "@/features/food/types";

export function DonationStatusBadge({ status }: { status: DonationStatus }) {
  const s = STATUS[status];
  return <Badge variant={s.tone}>{s.label}</Badge>;
}

export function EmptyState({ icon: Icon = UtensilsCrossed, title, children }: { icon?: typeof UtensilsCrossed; title: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed p-10 text-center">
      <Icon className="mx-auto size-8 text-muted-foreground" aria-hidden="true" />
      <p className="mt-2 font-medium">{title}</p>
      {children && <div className="mt-1 text-sm text-muted-foreground">{children}</div>}
    </div>
  );
}

/** Compact donation row used in lists. */
export function DonationCard({ d, extra }: { d: Donation; extra?: React.ReactNode }) {
  const open = d.status === "available" || d.status === "requested";
  return (
    <Link to={`/food/donations/${d.id}`} className="flex gap-4 rounded-lg border bg-card p-4 transition-colors hover:bg-muted/50">
      {d.photo_url ? (
        <img src={d.photo_url} alt="" className="size-20 shrink-0 rounded-md object-cover" />
      ) : (
        <span className="flex size-20 shrink-0 items-center justify-center rounded-md bg-forest-50 text-forest-700">
          <UtensilsCrossed className="size-7" aria-hidden="true" />
        </span>
      )}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <p className="font-medium">{d.title}</p>
          <DonationStatusBadge status={d.status} />
        </div>
        <p className="mt-0.5 text-sm text-muted-foreground">
          {formatQuantity(d.quantity, d.quantity_unit)} · {d.category_label} · {labelOf(DIETS, d.diet)}
        </p>
        {d.viewer_role !== "donor" && d.donor_rating !== undefined && (
          <p className="mt-0.5 flex items-center gap-2 text-xs text-muted-foreground">
            {d.donor_organization ?? d.donor_name} <RatingBadge rating={d.donor_rating} />
          </p>
        )}
        <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1">
            <MapPin className="size-3.5" aria-hidden="true" />
            {d.city}
            {d.distance_km != null && ` · ${d.distance_km} km (straight line)`}
          </span>
          {open && (
            <span className="inline-flex items-center gap-1">
              <Clock className="size-3.5" aria-hidden="true" /> Pickup by {relative(d.pickup_deadline)}
            </span>
          )}
        </p>
        {extra}
      </div>
    </Link>
  );
}
