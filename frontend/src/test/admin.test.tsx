import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
import type { Me } from "@/types/auth";

import { renderRoute } from "./render";

// Charts are irrelevant here and Recharts is slow to import in jsdom.
vi.mock("recharts", () => {
  const Pass = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  const Nothing = () => null;
  return { ResponsiveContainer: Pass, LineChart: Pass, BarChart: Pass, Line: Nothing, Bar: Nothing, XAxis: Nothing,
           YAxis: Nothing, CartesianGrid: Nothing, Tooltip: Nothing, Legend: Nothing };
});

const ADMIN: Me = {
  id: "a1", email: "admin@example.org", email_verified: true, roles: ["admin"], onboarding_completed: true,
  must_change_password: false, has_password: true, google_linked: false, created_at: "2026-12-05T00:00:00Z",
  profile: null, organizations: [], volunteer: null,
};

const today = new Date().toISOString().slice(0, 10);
const OVERVIEW = {
  users_total: 12, users_by_role: { citizen: 5, admin: 2 }, users_disabled: 1, organizations: { ngo_pending: 2, ngo_verified: 3 },
  donations_by_status: { available: 1 }, ewaste_by_status: {},
  food: { completed_donations: 4, estimated_meals: 120, estimated_meals_note: "Estimate note", open_donations: 1 },
  ewaste: { completed_collections: 2, recycled_weight_kg: 9.5, recycled_weight_note: "Weight note", open_requests: 3 },
  series: [{ date: today, food_completed: 1, ewaste_completed: 0, new_users: 2 }],
};
const USERS = { total: 1, items: [{ id: "u9", email: "qa@example.org", name: "QA", roles: ["citizen"], is_active: true, email_verified: false,
  onboarding_completed: true, google_linked: false, created_at: today, last_login_at: null, deleted_at: null, deleted_by_self: false, purge_on: null }] };

function mockGets() {
  vi.spyOn(api, "get").mockImplementation((async (url: string) => {
    const routes: Record<string, unknown> = {
      "/auth/me": ADMIN, "/admin/overview": OVERVIEW, "/admin/users": USERS, "/notifications": { items: [], unread: 0 },
      "/admin/ai/status": { text_model: "m", vision_model: "v", stats: [] },
      "/admin/history": { items: [{ kind: "food", id: "d1", title: "Veg biryani", subtitle: "", status: "completed", your_role: null,
        people: [{ label: "Donated by", name: "Ravi" }, { label: "Received by", name: "Annapurna" }], image_url: null, link: "/food/donations/d1",
        date: today, picked_up_at: null, delivered_at: null, completed: true, reviewed: false, can_rate: false, ratings: [] }] },
      "/admin/reviews": { stats: { total: 3, average: 4.3, hidden: 0, low: 1, food: 2, ewaste: 1 }, items: [] },
    };
    if (url in routes) return { data: routes[url] };
    throw new AxiosError("unexpected GET " + url, "404");
  }) as typeof api.get);
}

describe("admin page", () => {
  it("shows record-based figures and flags pending verifications", async () => {
    mockGets();
    renderRoute("/admin", { signedIn: true });
    expect(await screen.findByText("Waiting for verification")).toBeInTheDocument();
    expect(screen.getByText("120")).toBeInTheDocument();
    expect(screen.getByText(/2 organizations are waiting for verification/)).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Veg biryani" })).toHaveAttribute("href", "/food/donations/d1");
    expect(screen.getByText(/Donated: Ravi · Received: Annapurna/)).toBeInTheDocument();
    expect(await screen.findByText("4.3 ★")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Moderate reviews" }));
    expect(await screen.findByRole("tab", { name: "Reviews", selected: true })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Overview" }));
    await userEvent.click(screen.getByRole("button", { name: "Show as table" }));
    expect(screen.getByRole("columnheader", { name: "Food donations" })).toBeInTheDocument();
  });

  it("disables a user only after confirmation", async () => {
    mockGets();
    const post = vi.fn(async () => ({ data: { ...USERS.items[0], is_active: false } }) as AxiosResponse);
    renderRoute("/admin", { signedIn: true, post: post as never });
    await userEvent.click(await screen.findByRole("tab", { name: "Users" }));
    await userEvent.click(await screen.findByRole("button", { name: "Disable…" }));
    expect(post).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Disable account" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/admin/users/u9/status", { active: false }));
  });

  it("deletes after confirmation and offers restore for deleted accounts", async () => {
    const deleted = { ...USERS.items[0], id: "u8", email: "gone@example.org", deleted_at: today, deleted_by_self: false, purge_on: today };
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      const routes: Record<string, unknown> = {
        "/auth/me": ADMIN, "/admin/overview": OVERVIEW, "/notifications": { items: [], unread: 0 },
        "/admin/ai/status": { text_model: null, vision_model: null, stats: [] },
        "/admin/users": { total: 2, items: [USERS.items[0], deleted] },
      };
      if (url in routes) return { data: routes[url] };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    const post = vi.fn(async () => ({ data: {} }) as AxiosResponse);
    renderRoute("/admin", { signedIn: true, post: post as never });
    await userEvent.click(await screen.findByRole("tab", { name: "Users" }));
    expect(await screen.findByText(/erased permanently on/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Delete…" }));
    expect(post).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Delete (30-day restore)" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/admin/users/u9/delete", {}));
    await userEvent.click(screen.getByRole("button", { name: "Restore account" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/admin/users/u8/restore", {}));
  });

  it("lists platform history with ratings, and one user's history and ratings", async () => {
    const entry = {
      kind: "food", id: "d1", title: "Veg biryani", subtitle: "40 plates · Pune", status: "completed", your_role: null,
      people: [{ label: "Donated by", name: "Ravi" }, { label: "Received by", name: "Annapurna" }, { label: "Collected by", name: "Kiran" }],
      image_url: null, link: "/food/donations/d1", date: today, picked_up_at: today, delivered_at: today,
      completed: true, reviewed: false, can_rate: false, ratings: [{ by: "Donor", rating: 4, hidden: false }],
    };
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      const routes: Record<string, unknown> = {
        "/auth/me": ADMIN, "/admin/overview": OVERVIEW, "/admin/users": USERS, "/notifications": { items: [], unread: 0 },
        "/admin/history": { items: [entry] },
        "/admin/users/u9/history": { items: [{ ...entry, id: "e1", kind: "ewaste", title: "1 × Laptops", your_role: "citizen", link: "/ewaste/requests/e1" }] },
        "/reviews/users/u9?context=ewaste": { subject: "user", name: "QA", rating: { average: 4.5, count: 2 }, distribution: {}, reviews: [] },
      };
      if (url in routes) return { data: routes[url] };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    renderRoute("/admin", { signedIn: true });

    await userEvent.click(await screen.findByRole("tab", { name: "History" }));
    expect(await screen.findByRole("link", { name: "Veg biryani" })).toBeInTheDocument();
    expect(screen.getByText("Annapurna")).toBeInTheDocument();
    expect(screen.getByText("Kiran")).toBeInTheDocument();
    expect(screen.getByText(/Donor:/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /rate now/i })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Users" }));
    await userEvent.click(await screen.findByRole("button", { name: "History & ratings" }));
    const dialog = await screen.findByRole("dialog", { name: "QA" });
    expect(await within(dialog).findByRole("link", { name: "1 × Laptops" })).toBeInTheDocument();
    expect(within(dialog).getByText("Requester")).toBeInTheDocument();
    expect(within(dialog).getByText("As an e-waste requester")).toBeInTheDocument();
    expect(await within(dialog).findByText("4.5")).toBeInTheDocument();
  });

  it("is not available to non-admins", async () => {
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") return { data: { ...ADMIN, roles: ["citizen"] } };
      if (url === "/notifications") return { data: { items: [], unread: 0 } };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    renderRoute("/admin", { signedIn: true });
    expect(await screen.findByRole("heading", { name: "No access" })).toBeInTheDocument();
  });
});
