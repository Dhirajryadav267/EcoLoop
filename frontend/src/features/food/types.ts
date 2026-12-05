import type { RatingBrief } from "@/features/reviews/Reviews";
import type { LocationValue } from "@/types/auth";

export type DonationStatus =
  | "draft"
  | "available"
  | "requested"
  | "accepted"
  | "pickup_assigned"
  | "picked_up"
  | "delivered"
  | "completed"
  | "rejected"
  | "cancelled"
  | "expired";

export type RequestStatus = "pending" | "accepted" | "rejected" | "withdrawn" | "cancelled";
export type ViewerRole = "donor" | "ngo" | "collector" | "admin" | "public";

export interface Party {
  name: string;
  phone: string | null;
  email: string | null;
}

export interface FoodRequest {
  id: string;
  donation_id: string;
  status: RequestStatus;
  message: string | null;
  decision_note: string | null;
  created_at: string;
  decided_at: string | null;
  ngo_id: string;
  ngo_name: string;
  ngo_city: string;
  ngo_distance_km: number | null;
  ngo_contact: Party | null;
  ngo_rating?: RatingBrief | null;
}

export interface Pickup {
  assignee_name: string | null;
  assignee_phone: string | null;
  assignee_is_ngo_team: boolean;
  assigned_at: string | null;
  picked_up_at: string | null;
  delivered_at: string | null;
  notes: string | null;
}

export interface Donation {
  id: string;
  status: DonationStatus;
  status_note: string | null;
  title: string;
  description: string | null;
  category: string;
  category_label: string;
  diet: "veg" | "non_veg" | "vegan";
  quantity: number;
  quantity_unit: string;
  prepared_at: string;
  storage_method: string;
  storage_temperature_c: number | null;
  safe_until: string | null;
  pickup_deadline: string;
  pickup_notes: string | null;
  photo_url: string | null;
  photo_file_id: string | null;
  donor_name: string;
  donor_organization: string | null;
  donor_id?: string | null;
  donor_rating?: RatingBrief | null;
  location: LocationValue | null;
  approx_latitude: number;
  approx_longitude: number;
  city: string;
  distance_km: number | null;
  published_at: string | null;
  created_at: string;
  completed_at: string | null;
  viewer_role: ViewerRole;
  donor_contact: Party | null;
  requests: FoodRequest[] | null;
  my_request: FoodRequest | null;
  accepted_ngo: Party | null;
  pickup: Pickup | null;
  can_request: boolean;
  timeline: { action: string; at: string; note: string | null; by?: string | null }[] | null;
}

export interface DonationList {
  items: Donation[];
  total: number;
}

export interface Match {
  organization_id: string;
  name: string;
  city: string;
  distance_km: number;
  score: number;
  reasons: string[];
  has_requested: boolean;
}

export interface VolunteerCandidate {
  user_id: string;
  name: string;
  distance_km: number;
  vehicle_type: string;
  available_today: boolean;
}

export interface FoodSummary {
  completed_donations: number;
  quantity_by_unit: Record<string, number>;
  estimated_meals: number;
  estimated_meals_note: string;
  active_donors_30d: number;
  participating_ngos: number;
  completion_rate: number | null;
  completion_rate_note: string;
  open_donations: number;
}

export interface Category {
  slug: string;
  label: string;
}
