import type { DonationStatus, RequestStatus } from "@/features/food/types";

export const STATUS: Record<DonationStatus, { label: string; tone: "success" | "warning" | "danger" | "outline" | "default" }> = {
  draft: { label: "Draft", tone: "outline" },
  available: { label: "Available", tone: "success" },
  requested: { label: "Requested", tone: "warning" },
  accepted: { label: "Accepted", tone: "default" },
  pickup_assigned: { label: "Pickup assigned", tone: "default" },
  picked_up: { label: "Picked up", tone: "default" },
  delivered: { label: "Delivered", tone: "default" },
  completed: { label: "Completed", tone: "success" },
  rejected: { label: "Removed", tone: "danger" },
  cancelled: { label: "Cancelled", tone: "outline" },
  expired: { label: "Expired", tone: "outline" },
};

export const REQUEST_STATUS: Record<RequestStatus, string> = {
  pending: "Waiting for donor",
  accepted: "Accepted",
  rejected: "Declined",
  withdrawn: "Withdrawn",
  cancelled: "Closed",
};

export const DIETS = [
  { value: "veg", label: "Vegetarian" },
  { value: "non_veg", label: "Non-vegetarian" },
  { value: "vegan", label: "Vegan" },
];

export const UNITS = [
  { value: "plates", label: "plates" },
  { value: "portions", label: "portions" },
  { value: "kg", label: "kg" },
  { value: "litres", label: "litres" },
  { value: "packets", label: "packets" },
  { value: "boxes", label: "boxes" },
  { value: "items", label: "items" },
];

export const STORAGE = [
  { value: "room_temperature", label: "Room temperature" },
  { value: "refrigerated", label: "Refrigerated" },
  { value: "frozen", label: "Frozen" },
  { value: "hot_holding", label: "Kept hot" },
];

export const TIMELINE: Record<string, string> = {
  created: "Listing created",
  updated: "Listing edited",
  published: "Published",
  requested: "An NGO requested it",
  request_accepted: "Donor accepted a request",
  request_rejected: "Donor declined a request",
  request_withdrawn: "An NGO withdrew its request",
  pickup_assigned: "Pickup assigned",
  pickup_declined: "Collector handed the pickup back",
  picked_up: "Picked up",
  delivered: "Delivered",
  completed: "Completed",
  cancelled: "Cancelled",
  expired: "Expired",
  removed_by_admin: "Removed by EcoLoop",
};

/** The forward path shown as a progress tracker. */
export const PROGRESS: DonationStatus[] = ["available", "requested", "accepted", "pickup_assigned", "picked_up", "delivered", "completed"];

export const labelOf = (list: { value: string; label: string }[], v: string) => list.find((x) => x.value === v)?.label ?? v;

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** "in 2 h 15 min" / "45 min ago" — relative to now. */
export function relative(iso: string): string {
  const diff = new Date(iso).getTime() - Date.now();
  const mins = Math.round(Math.abs(diff) / 60000);
  const text = mins < 60 ? `${mins} min` : mins < 48 * 60 ? `${Math.floor(mins / 60)} h ${mins % 60} min` : `${Math.round(mins / 1440)} days`;
  return diff >= 0 ? `in ${text}` : `${text} ago`;
}

export function formatQuantity(q: number, unit: string): string {
  return `${Number.isInteger(q) ? q : q.toFixed(1)} ${unit}`;
}
