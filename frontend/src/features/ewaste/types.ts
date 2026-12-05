import type { RatingBrief } from "@/features/reviews/Reviews";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { Party } from "@/features/food/types";
import { api } from "@/services/api";
import type { LocationValue } from "@/types/auth";

export type EwasteStatus =
  | "requested"
  | "ai_classified"
  | "user_confirmed"
  | "matched"
  | "accepted"
  | "pickup_scheduled"
  | "picked_up"
  | "received_by_recycler"
  | "processing"
  | "recycled"
  | "completed"
  | "rejected"
  | "cancelled";

export interface EwasteCategory {
  slug: string;
  label: string;
  description: string | null;
}

export interface Classification {
  prediction_id: string;
  status: "ok" | "low_confidence" | "unavailable" | "error";
  provider: string;
  model_version: string | null;
  predicted_category: string | null;
  confidence: number | null;
  top: { category: string; label: string; likelihood: number }[];
  requires_manual_selection: boolean;
  threshold: number;
  message: string;
}

export interface EwasteItem {
  id: string;
  photo_url: string | null;
  ai_predicted_category: string | null;
  ai_predicted_label: string | null;
  ai_confidence: number | null;
  confirmed_category: string;
  confirmed_label: string;
  ai_agreed: boolean | null;
  description: string | null;
  quantity: number;
  approx_weight_kg: number | null;
  condition: "working" | "repairable" | "not_working" | "unknown";
}

export interface EwasteRequest {
  id: string;
  status: EwasteStatus;
  status_note: string | null;
  viewer_role: "citizen" | "recycler" | "admin";
  items: EwasteItem[];
  total_items: number;
  estimated_weight_kg: number | null;
  location: LocationValue | null;
  approx_latitude: number;
  approx_longitude: number;
  city: string;
  distance_km: number | null;
  preferred_from: string;
  preferred_to: string;
  notes: string | null;
  recycler: Party | null;
  recycler_id: string | null;
  recycler_rating?: RatingBrief | null;
  citizen: Party | null;
  citizen_id?: string | null;
  citizen_rating?: RatingBrief | null;
  pickup: { scheduled_for: string; collector_name: string | null; collector_phone: string | null; picked_up_at: string | null; notes: string | null } | null;
  received_weight_kg: number | null;
  received_notes: string | null;
  created_at: string;
  completed_at: string | null;
  timeline: { action: string; at: string; note: string | null; by?: string | null }[] | null;
}

export interface RecyclerMatch {
  organization_id: string;
  name: string;
  city: string;
  distance_km: number;
  score: number;
  eligible: boolean;
  reasons: string[];
  missing_categories: string[];
  rating?: RatingBrief | null;
}

export interface EwasteSummary {
  completed_collections: number;
  items_collected: number;
  recycled_weight_kg: number;
  recycled_weight_note: string;
  items_by_category: Record<string, number>;
  active_recyclers: number;
  open_requests: number;
}

export const EWASTE_STATUS: Record<EwasteStatus, { label: string; tone: "success" | "warning" | "danger" | "outline" | "default" }> = {
  requested: { label: "Requested", tone: "outline" },
  ai_classified: { label: "Classified", tone: "outline" },
  user_confirmed: { label: "Choose a recycler", tone: "warning" },
  matched: { label: "Waiting for recycler", tone: "warning" },
  accepted: { label: "Accepted", tone: "default" },
  pickup_scheduled: { label: "Pickup scheduled", tone: "default" },
  picked_up: { label: "Picked up", tone: "default" },
  received_by_recycler: { label: "Received", tone: "default" },
  processing: { label: "Processing", tone: "default" },
  recycled: { label: "Recycled", tone: "success" },
  completed: { label: "Completed", tone: "success" },
  rejected: { label: "Declined, choose another", tone: "danger" },
  cancelled: { label: "Cancelled", tone: "outline" },
};

export const CONDITIONS = [
  { value: "working", label: "Working" },
  { value: "repairable", label: "Repairable" },
  { value: "not_working", label: "Not working" },
  { value: "unknown", label: "Not sure" },
];

export const EWASTE_TIMELINE: Record<string, string> = {
  requested: "Request created",
  ai_classified: "Photos classified (suggestions)",
  user_confirmed: "Items confirmed",
  matched: "Recycler chosen",
  accepted: "Recycler accepted",
  rejected: "Recycler declined",
  pickup_scheduled: "Pickup scheduled",
  pickup_rescheduled: "Pickup rescheduled",
  picked_up: "Picked up",
  received: "Received by recycler",
  processing: "Processing",
  recycled: "Recycled",
  completed: "Completed",
  cancelled: "Cancelled",
};

export const EWASTE_PROGRESS: EwasteStatus[] = [
  "user_confirmed", "matched", "accepted", "pickup_scheduled", "picked_up", "received_by_recycler", "processing", "recycled", "completed",
];

export const ewasteKey = (id: string) => ["ewaste", "request", id] as const;

export function useEwasteCategories() {
  return useQuery({
    queryKey: ["ewaste", "categories"],
    queryFn: async () => (await api.get<EwasteCategory[]>("/ewaste/categories")).data,
    staleTime: 60 * 60_000,
  });
}

export function useEwasteRequest(id: string) {
  return useQuery({
    queryKey: ewasteKey(id),
    queryFn: async () => (await api.get<EwasteRequest>(`/ewaste/requests/${id}`)).data,
    enabled: Boolean(id),
    refetchInterval: 15_000, // the other side's actions show up without a reload
  });
}

export function useEwasteAction(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ path, body }: { path: string; body?: unknown }) => (await api.post<EwasteRequest>(path, body ?? {})).data,
    onSuccess: (data) => {
      qc.setQueryData(ewasteKey(id), data);
      void qc.invalidateQueries({ queryKey: ["ewaste"], predicate: (q) => q.queryKey[1] !== "request" });
      void qc.invalidateQueries({ queryKey: ["feed"] });
    },
  });
}

export function useEwasteSummary(scope: "platform" | "mine") {
  return useQuery({
    queryKey: ["ewaste", "summary", scope],
    queryFn: async () => (await api.get<EwasteSummary>(scope === "mine" ? "/ewaste/impact/mine" : "/analytics/ewaste/summary")).data,
  });
}
