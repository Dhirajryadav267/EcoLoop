import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import type { Donation } from "@/features/food/types";
import { api } from "@/services/api";
import type { Me } from "@/types/auth";

import { renderRoute } from "./render";

vi.mock("@/components/MapView", () => ({ MapView: () => <div>map</div> }));

const LOC = { address_line: "12 MG Road", city: "Pune", region: "MH", postal_code: "411001", country: "IN", latitude: 18.52, longitude: 73.87 };
const DONOR: Me = {
  id: "u1", email: "d@example.org", email_verified: true, roles: ["food_donor"], onboarding_completed: true,
  must_change_password: false, has_password: true, google_linked: false, created_at: "2026-12-05T00:00:00Z",
  profile: { full_name: "Ravi", phone: null, ...LOC }, organizations: [], volunteer: null,
};
const now = new Date().toISOString();
const COMPLETED: Donation = {
  id: "d1", status: "completed", status_note: null, title: "Veg biryani", description: null, category: "cooked_meals",
  category_label: "Cooked meals", diet: "veg", quantity: 40, quantity_unit: "plates", prepared_at: now,
  storage_method: "hot_holding", storage_temperature_c: null, safe_until: null, pickup_deadline: now, pickup_notes: null,
  photo_url: null, photo_file_id: null, donor_name: "Ravi", donor_organization: null, location: LOC, approx_latitude: 18.52,
  approx_longitude: 73.87, city: "Pune", distance_km: null, published_at: now, created_at: now, completed_at: now,
  viewer_role: "donor", donor_contact: null, accepted_ngo: null, pickup: null, can_request: false, my_request: null, timeline: [],
  requests: [{ id: "r1", donation_id: "d1", status: "accepted", message: null, decision_note: null, created_at: now, decided_at: now,
    ngo_id: "o1", ngo_name: "Annapurna", ngo_city: "Pune", ngo_distance_km: 1.2, ngo_contact: null,
    ngo_rating: { average: 4.5, count: 2 } }],
};

describe("reviews", () => {
  it("lets the donor rate the NGO after completion and shows the NGO's reviews", async () => {
    let reviewed = false;
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") return { data: DONOR };
      if (url === "/notifications") return { data: { items: [], unread: 0 } };
      if (url === "/food/donations/d1") return { data: COMPLETED };
      if (url === "/food/donations/d1/reviews") return { data: {
        your_role: "donor", can_review: !reviewed, reason: reviewed ? "You've already reviewed this donation." : null,
        closes_at: null, subject_name: "Annapurna",
        reviews: reviewed ? [{ id: "rv1", rating: 5, comment: "Very kind", reviewer_role: "donor", reviewer_name: "Ravi", created_at: now, mine: true }] : [],
      } };
      if (url === "/reviews/organizations/o1") return { data: {
        subject: "organization", name: "Annapurna", rating: { average: 4.5, count: 2 }, distribution: { 1: 0, 2: 0, 3: 0, 4: 1, 5: 1 },
        reviews: [{ id: "x", rating: 5, comment: "Great team", reviewer_role: "donor", reviewer_name: "Meera", item_title: "Rotis", context: "food", created_at: now, mine: false }],
      } };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    const post = vi.fn(async (url: string, _body?: unknown) => {
      if (url === "/food/donations/d1/reviews") {
        reviewed = true;
        return { data: { id: "rv1" } } as AxiosResponse;
      }
      throw new AxiosError("unexpected POST " + url);
    });
    renderRoute("/food/donations/d1", { signedIn: true, post: post as never });

    // Posting needs a star rating first.
    await userEvent.click(await screen.findByRole("button", { name: "Post review" }));
    expect(screen.getByText("Choose a star rating.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "5 stars" }));
    await userEvent.type(screen.getByLabelText(/Comment/), "Very kind");
    await userEvent.click(screen.getByRole("button", { name: "Post review" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/food/donations/d1/reviews", { rating: 5, comment: "Very kind" }));
    expect(await screen.findByText("Very kind")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Post review" })).toBeNull();
  });

  it("shows each requesting NGO's rating, which opens its reviews", async () => {
    const requested: Donation = { ...COMPLETED, status: "requested", completed_at: null,
      requests: [{ ...COMPLETED.requests![0], status: "pending" }] };
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") return { data: DONOR };
      if (url === "/notifications") return { data: { items: [], unread: 0 } };
      if (url === "/food/donations/d1") return { data: requested };
      if (url === "/reviews/organizations/o1") return { data: {
        subject: "organization", name: "Annapurna", rating: { average: 4.5, count: 2 }, distribution: { 1: 0, 2: 0, 3: 0, 4: 1, 5: 1 },
        reviews: [{ id: "x", rating: 5, comment: "Great team", reviewer_role: "donor", reviewer_name: "Meera", item_title: "Rotis", context: "food", created_at: now, mine: false }],
      } };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    renderRoute("/food/donations/d1", { signedIn: true });

    expect(await screen.findByText("Your turn")).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: /Rated 4.5 out of 5 from 2 reviews/ }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Great team")).toBeInTheDocument();
    expect(within(dialog).getByText("For “Rotis”")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Close reviews" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
