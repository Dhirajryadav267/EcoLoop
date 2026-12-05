export type Role = "citizen" | "food_donor" | "ngo" | "recycler" | "volunteer" | "admin";

export const SELF_SERVICE_ROLES: { role: Exclude<Role, "admin">; label: string; description: string }[] = [
  { role: "citizen", label: "Citizen", description: "Request collection of unwanted electronics and track it to recycling." },
  { role: "food_donor", label: "Food donor", description: "List surplus food from your restaurant, hotel, shop or event." },
  { role: "ngo", label: "NGO", description: "Find and request donated food for the people you serve." },
  { role: "recycler", label: "Recycler", description: "Receive and process e-waste collection requests." },
  { role: "volunteer", label: "Volunteer", description: "Help pick up and deliver donations." },
];

export const ROLE_LABELS: Record<Role, string> = {
  citizen: "Citizen",
  food_donor: "Food donor",
  ngo: "NGO",
  recycler: "Recycler",
  volunteer: "Volunteer",
  admin: "Administrator",
};

export interface Profile {
  full_name: string;
  phone: string | null;
  address_line: string | null;
  city: string | null;
  region: string | null;
  postal_code: string | null;
  country: string | null;
  latitude: number | null;
  longitude: number | null;
}

export interface Me {
  id: string;
  email: string;
  email_verified: boolean;
  roles: Role[];
  onboarding_completed: boolean;
  must_change_password: boolean;
  has_password: boolean;
  google_linked: boolean;
  created_at: string;
  profile: Profile | null;
}

export interface SessionResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: Me;
}

export interface Providers {
  google: boolean;
  password_reset_email: boolean;
}
