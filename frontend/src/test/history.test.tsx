import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
import type { Me } from "@/types/auth";

import { renderRoute } from "./render";

const NGO_USER: Me = {
  id: "u2", email: "n@example.org", email_verified: true, roles: ["ngo"], onboarding_completed: true,
  must_change_password: false, has_password: true, google_linked: false, created_at: "2026-12-05T00:00:00Z",
  profile: { full_name: "Asha Rao", phone: null, address_line: "1 Road", city: "Pune", region: "MH", postal_code: "411001", country: "IN", latitude: 18.5, longitude: 73.8 },
  organizations: [], volunteer: null,
};
const now = new Date().toISOString();

describe("history", () => {
  it("shows who donated, received and collected each item", async () => {
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") return { data: NGO_USER };
      if (url === "/notifications") return { data: { items: [], unread: 0 } };
      if (url === "/history") return { data: { items: [{
        kind: "food", id: "d1", title: "Veg biryani", subtitle: "40 plates Â· Pune", status: "completed", your_role: "ngo",
        people: [{ label: "Donated by", name: "Ravi" }, { label: "Received by", name: "Annapurna" }, { label: "Collected by", name: "Kiran" }],
        image_url: null, link: "/food/donations/d1", date: now, picked_up_at: now, delivered_at: now,
        completed: true, reviewed: false, can_rate: true,
      }] } };
      throw new Error(`unexpected ${url}`);
    }) as never);

    renderRoute("/history", { signedIn: true });
    expect(await screen.findByRole("link", { name: "Veg biryani" })).toHaveAttribute("href", "/food/donations/d1");
    expect(screen.getByText("Ravi")).toBeInTheDocument();
    expect(screen.getByText("Annapurna")).toBeInTheDocument();
    expect(screen.getByText("Kiran")).toBeInTheDocument();
    expect(screen.getByText("Your NGO received")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /rate now/i })).toHaveAttribute("href", "/food/donations/d1#reviews");
  });
});
