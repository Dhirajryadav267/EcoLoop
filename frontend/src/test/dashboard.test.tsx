import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError } from "axios";
import { describe, expect, it, vi } from "vitest";

import type { MapPoint } from "@/components/MapView";
import { api } from "@/services/api";
import type { Me } from "@/types/auth";

import { renderRoute } from "./render";

// Leaflet needs a real layout engine; render the points as a plain list instead.
vi.mock("@/components/MapView", () => ({
  MAP_COLORS: {},
  MapView: ({ points }: { points: MapPoint[] }) => (
    <ul aria-label="Map points">{points.map((p) => <li key={p.id}>{p.label}</li>)}</ul>
  ),
}));

const ME: Me = {
  id: "u1", email: "c@example.org", email_verified: true, roles: ["citizen", "food_donor"], onboarding_completed: true,
  must_change_password: false, has_password: true, google_linked: false, created_at: "2026-12-05T00:00:00Z",
  profile: null, organizations: [], volunteer: null,
};

const base = { subtitle: "", approximate: false, distance_km: 1.2, status: "available", mine: false, created_at: null, deadline: null };
const FEED = {
  origin: [18.52, 73.85], radius_km: 25,
  items: [
    { ...base, kind: "food", id: "f1", title: "Veg biryani", image_url: "https://storage.example/f1.jpg", latitude: 18.53, longitude: 73.86, link: "/food/donations/f1" },
    { ...base, kind: "ewaste", id: "e1", title: "Old laptop", image_url: null, latitude: 18.51, longitude: 73.84, link: "/ewaste/requests/e1", mine: true },
    { ...base, kind: "ngo", id: "n1", title: "Helping Hands", image_url: null, latitude: 18.5, longitude: 73.8, link: null },
  ],
};

function mockGets(feed: () => Promise<unknown>) {
  vi.spyOn(api, "get").mockImplementation((async (url: string) => {
    if (url === "/auth/me") return { data: ME };
    if (url === "/notifications") return { data: { items: [], unread: 0 } };
    if (url === "/feed/nearby") return feed();
    throw new AxiosError("unexpected GET " + url, "404");
  }) as typeof api.get);
}

describe("dashboard live feed", () => {
  it("lists nearby items with photos and filters by module", async () => {
    mockGets(async () => ({ data: FEED }));
    renderRoute("/dashboard", { signedIn: true });

    const biryani = await screen.findByRole("link", { name: /Veg biryani/ });
    expect(biryani).toHaveAttribute("href", "/food/donations/f1");
    expect(biryani.querySelector("img")).toHaveAttribute("src", "https://storage.example/f1.jpg");
    expect(screen.getByRole("link", { name: /Old laptop/ })).toHaveTextContent("Yours");
    const map = await screen.findByRole("list", { name: "Map points" });
    expect(within(map).getByText("Helping Hands")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Food" }));
    expect(screen.queryByRole("link", { name: /Old laptop/ })).toBeNull();
    expect(screen.getByRole("link", { name: /Veg biryani/ })).toBeInTheDocument();

    const calls = vi.mocked(api.get).mock.calls.filter(([u]) => u === "/feed/nearby").length;
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await vi.waitFor(() => expect(vi.mocked(api.get).mock.calls.filter(([u]) => u === "/feed/nearby").length).toBe(calls + 1));

    await userEvent.click(screen.getByRole("tab", { name: "E-waste" }));
    expect(screen.queryByRole("link", { name: /Veg biryani/ })).toBeNull();
    expect(screen.getByRole("link", { name: /Old laptop/ })).toBeInTheDocument();
  });

  it("asks for a location when the account has none", async () => {
    const err = new AxiosError("422", "ERR_BAD_REQUEST", undefined, undefined, {
      status: 422, data: { error: { code: "location_required", message: "Add a location." } },
    } as never);
    mockGets(async () => { throw err; });
    renderRoute("/dashboard", { signedIn: true });
    expect(await screen.findByText(/Add your location to see what's near you/)).toBeInTheDocument();
  });

  it("previews other people's posts and can show posts everywhere", async () => {
    const feed = vi.fn(async () => ({ data: { ...FEED, items: [
      { ...base, kind: "ewaste", id: "e9", title: "1 × Phones", image_url: "https://storage.example/e9.jpg", latitude: 18.51, longitude: 73.84,
        link: null, approximate: true, author: "Asha", created_at: new Date().toISOString() },
    ] } }));
    mockGets(feed);
    renderRoute("/dashboard", { signedIn: true });

    await userEvent.click(await screen.findByRole("button", { name: "Preview: 1 × Phones" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Asha")).toBeInTheDocument();
    expect(within(dialog).getByText(/approximate area/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getAllByRole("button", { name: "Close" })[0]);
    expect(screen.queryByRole("dialog")).toBeNull();

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Distance" }), "Everywhere");
    await vi.waitFor(() => expect(feed).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.get)).toHaveBeenCalledWith("/feed/nearby", expect.objectContaining({ params: { everywhere: true } }));
  });
});

describe("dashboard history and reviews", () => {
  it("shows recent history with who was involved, and the user's ratings per role", async () => {
    const now = new Date().toISOString();
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") return { data: ME };
      if (url === "/notifications") return { data: { items: [], unread: 0 } };
      if (url === "/feed/nearby") return { data: { ...FEED, items: [] } };
      if (url === "/history") return { data: { items: [{
        kind: "food", id: "d9", title: "Dal and rice", subtitle: "", status: "completed", your_role: "donor",
        people: [{ label: "Donated by", name: "Me" }, { label: "Received by", name: "Annapurna" }, { label: "Collected by", name: "Kiran" }],
        image_url: null, link: "/food/donations/d9", date: now, picked_up_at: now, delivered_at: now, completed: true, reviewed: false, can_rate: true,
      }] } };
      if (url === "/reviews/users/u1?context=food") return { data: { subject: "user", name: "C", rating: { average: 4, count: 1 }, distribution: {},
        reviews: [{ id: "rv1", rating: 4, comment: "Well packed", reviewer_role: "ngo", reviewer_name: "Annapurna", item_title: "Dal and rice", created_at: now, mine: false }] } };
      if (url === "/reviews/users/u1?context=ewaste") return { data: { subject: "user", name: "C", rating: { average: null, count: 0 }, distribution: {}, reviews: [] } };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    renderRoute("/dashboard", { signedIn: true });

    const history = await screen.findByRole("region", { name: "Your recent history" });
    expect(await within(history).findByRole("link", { name: "Dal and rice" })).toHaveAttribute("href", "/food/donations/d9");
    expect(within(history).getByText(/Received by: Annapurna · Collected by: Kiran/)).toBeInTheDocument();
    expect(within(history).getByText(/waiting for your rating/)).toBeInTheDocument();
    expect(within(history).getByRole("link", { name: /Rate now/ })).toHaveAttribute("href", "/food/donations/d9#reviews");

    const reviews = screen.getByRole("region", { name: "Your ratings & reviews" });
    expect(within(reviews).getByText("As a food donor")).toBeInTheDocument();
    expect(within(reviews).getByText("As an e-waste requester")).toBeInTheDocument();
    expect(await within(reviews).findByText("“Well packed”")).toBeInTheDocument();
  });
});
