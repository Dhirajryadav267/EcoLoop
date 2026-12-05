import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import type { Donation } from "@/features/food/types";
import { api } from "@/services/api";
import type { Me, Organization } from "@/types/auth";

import { renderRoute } from "./render";

vi.mock("@/features/onboarding/LocationPicker", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/onboarding/LocationPicker")>();
  return { ...actual, LocationPicker: () => <div>map</div> };
});
vi.mock("@/components/MapView", () => ({ MapView: () => <div>map</div> }));

const LOC = { address_line: "12 MG Road", city: "Pune", region: "MH", postal_code: "411001", country: "IN", latitude: 18.52, longitude: 73.87 };

const base: Me = {
  id: "u1",
  email: "d@example.org",
  email_verified: true,
  roles: ["food_donor"],
  onboarding_completed: true,
  must_change_password: false,
  has_password: true,
  google_linked: false,
  created_at: "2026-12-05T00:00:00Z",
  profile: { full_name: "Ravi", phone: "+91 98765 43210", ...LOC },
  organizations: [],
  volunteer: null,
};

const ngoOrg = (status: Organization["verification_status"]): Organization => ({
  id: "o1", kind: "ngo", name: "Annapurna", business_type: null, registration_number: "R1", description: null,
  contact_phone: null, contact_email: null, website: null, location: LOC, service_radius_km: 10, daily_meal_capacity: 100,
  monthly_capacity_kg: null, accepted_food_categories: ["cooked_meals"], accepted_ewaste_categories: null,
  verification_status: status, verification_note: null, created_at: "2026-12-05T00:00:00Z",
});

const DONATION: Donation = {
  id: "d1", status: "requested", status_note: null, title: "Veg biryani", description: null, category: "cooked_meals",
  category_label: "Cooked meals", diet: "veg", quantity: 40, quantity_unit: "plates", prepared_at: new Date().toISOString(),
  storage_method: "hot_holding", storage_temperature_c: null, safe_until: null,
  pickup_deadline: new Date(Date.now() + 3 * 3600_000).toISOString(), pickup_notes: null, photo_url: null, photo_file_id: null,
  donor_name: "Ravi", donor_organization: null, location: LOC, approx_latitude: 18.52, approx_longitude: 73.87, city: "Pune",
  distance_km: null, published_at: new Date().toISOString(), created_at: new Date().toISOString(), completed_at: null,
  viewer_role: "donor", donor_contact: null, accepted_ngo: null, pickup: null, can_request: false, my_request: null,
  timeline: [{ action: "created", at: new Date().toISOString(), note: null }],
  requests: [{ id: "r1", donation_id: "d1", status: "pending", message: "Can collect at 5", decision_note: null,
    created_at: new Date().toISOString(), decided_at: null, ngo_id: "o1", ngo_name: "Annapurna", ngo_city: "Pune",
    ngo_distance_km: 1.2, ngo_contact: null }],
};

function mockGets(me: Me, extra: Record<string, unknown> = {}) {
  vi.spyOn(api, "get").mockImplementation((async (url: string) => {
    if (url === "/auth/me") return { data: me };
    if (url === "/food/categories") return { data: [{ slug: "cooked_meals", label: "Cooked meals" }, { slug: "bakery", label: "Bakery" }] };
    if (url in extra) return { data: extra[url] };
    if (url === "/auth/providers") return { data: { google: false, password_reset_email: false } };
    throw new AxiosError("unexpected GET " + url, "404");
  }) as typeof api.get);
}

describe("donation form", () => {
  it("validates, then submits a complete listing with timezone-aware times", async () => {
    mockGets(base);
    const post = vi.fn(async () => ({ data: { ...DONATION, id: "new1", status: "available", requests: [] } }) as AxiosResponse);
    renderRoute("/food/donations/new", { signedIn: true, post });

    const publish = await screen.findByRole("button", { name: "Publish donation" });
    await userEvent.click(publish);
    expect(screen.getByText("Give the donation a short title.")).toBeInTheDocument();
    expect(screen.getByText("Choose a category.")).toBeInTheDocument();
    expect(post).not.toHaveBeenCalledWith("/food/donations", expect.anything());

    await userEvent.type(screen.getByLabelText("Title"), "Veg biryani");
    await userEvent.click(screen.getByText("Cooked meals"));
    await userEvent.click(screen.getByText("Vegetarian"));
    await userEvent.type(screen.getByLabelText("Quantity"), "40");
    await userEvent.selectOptions(screen.getByLabelText("How is it stored?"), "hot_holding");
    await userEvent.click(screen.getByRole("button", { name: "Publish donation" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/food/donations", expect.objectContaining({ publish: true })));
    const body = (post.mock.calls.find((c) => (c as unknown[])[0] === "/food/donations") as unknown[])[1] as Record<string, unknown>;
    expect(body).toMatchObject({ title: "Veg biryani", category: "cooked_meals", diet: "veg", quantity: 40, quantity_unit: "plates", storage_method: "hot_holding" });
    expect(String(body.pickup_deadline)).toMatch(/Z$/); // ISO with timezone
    expect(body.pickup_location).toMatchObject({ city: "Pune", latitude: 18.52 });
  });
});

describe("donation detail (donor)", () => {
  it("lets the donor accept a pending request", async () => {
    mockGets(base, { "/food/donations/d1": DONATION, "/food/donations/d1/matches": [] });
    const post = vi.fn(async () => ({ data: { ...DONATION, status: "accepted", requests: [{ ...DONATION.requests![0], status: "accepted" }] } }) as AxiosResponse);
    renderRoute("/food/donations/d1", { signedIn: true, post });

    expect(await screen.findByText("Annapurna")).toBeInTheDocument();
    expect(screen.getByText("“Can collect at 5”")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Accept" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/food/requests/r1/accept", {}));
    expect((await screen.findAllByText("Accepted")).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Accept" })).not.toBeInTheDocument();
  });
});

describe("discover page", () => {
  it("explains that unverified NGOs must wait", async () => {
    mockGets({ ...base, roles: ["ngo"], organizations: [ngoOrg("pending")] });
    renderRoute("/food/discover", { signedIn: true });
    expect(await screen.findByRole("heading", { name: "Waiting for verification" })).toBeInTheDocument();
  });

  it("lists nearby donations for a verified NGO", async () => {
    const item = { ...DONATION, viewer_role: "public", location: null, distance_km: 1.4, requests: null, can_request: true };
    mockGets({ ...base, roles: ["ngo"], organizations: [ngoOrg("verified")] }, { "/food/discover": { items: [item], total: 1 } });
    renderRoute("/food/discover", { signedIn: true });
    expect(await screen.findByText("Veg biryani")).toBeInTheDocument();
    expect(screen.getByText(/1.4 km \(straight line\)/)).toBeInTheDocument();
  });
});
