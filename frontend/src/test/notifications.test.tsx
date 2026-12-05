import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
import type { Me } from "@/types/auth";

import { renderRoute } from "./render";

const ME: Me = {
  id: "u1", email: "n@example.org", email_verified: false, roles: ["ngo"], onboarding_completed: true,
  must_change_password: false, has_password: true, google_linked: false, created_at: "2026-12-05T00:00:00Z",
  profile: null, organizations: [], volunteer: null,
};

describe("notification bell", () => {
  it("shows the unread count, opens the list and marks an item read when opened", async () => {
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") return { data: ME };
      if (url === "/notifications") return { data: { unread: 2, items: [
        { id: "n1", kind: "food.new_listing", title: "New donation near you: Bread", body: "10 items of bakery in Pune.", link: "/notifications", created_at: new Date().toISOString(), read: false },
        { id: "n2", kind: "food.requested", title: "Older one", body: null, link: null, created_at: new Date().toISOString(), read: true },
      ] } };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    const post = vi.fn(async () => ({ data: { unread: 1 } }) as AxiosResponse);
    renderRoute("/dashboard", { signedIn: true, post: post as never });

    const bells = await screen.findAllByRole("button", { name: "Notifications, 2 unread" });
    await userEvent.click(bells[0]);
    await userEvent.click(await screen.findByText("New donation near you: Bread"));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/notifications/n1/read", undefined));
  });

  it("asks unconfirmed accounts to confirm their email", async () => {
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") return { data: ME };
      if (url === "/notifications") return { data: { unread: 0, items: [] } };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    const post = vi.fn(async () => ({ data: { message: "We've sent a new confirmation link to n@example.org." } }) as AxiosResponse);
    renderRoute("/dashboard", { signedIn: true, post: post as never });
    await userEvent.click(await screen.findByRole("button", { name: /Resend link/ }));
    expect(await screen.findByText(/sent a new confirmation link/)).toBeInTheDocument();
    expect(post).toHaveBeenCalledWith("/auth/email/resend", undefined);
  });

  it("clears the badge after Mark all read, even before the list reloads", async () => {
    // The server keeps reporting the old count, so only the immediate update can clear it.
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") return { data: ME };
      if (url === "/notifications") return { data: { unread: 2, items: [
        { id: "n1", kind: "x", title: "One", body: null, link: null, created_at: new Date().toISOString(), read: false },
        { id: "n2", kind: "x", title: "Two", body: null, link: null, created_at: new Date().toISOString(), read: false },
      ] } };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    let release: () => void = () => undefined;
    const post = vi.fn(() => new Promise((resolve) => { release = () => resolve({ data: { unread: 0 } }); }));
    renderRoute("/dashboard", { signedIn: true, post: post as never });

    const bells = await screen.findAllByRole("button", { name: "Notifications, 2 unread" });
    await userEvent.click(bells[0]);
    await userEvent.click(screen.getByRole("button", { name: "Mark all read" }));
    expect(await screen.findAllByRole("button", { name: "Notifications" })).not.toHaveLength(0);
    expect(post).toHaveBeenCalledWith("/notifications/read-all", undefined);
    release();
  });
});

describe("notifications page", () => {
  it("filters by category, asks for ratings and links to history and reviews", async () => {
    const now = new Date().toISOString();
    const REVIEW = { id: "r1", kind: "review.request", title: "Rate Annapurna for “Rotis”", body: null, link: "/food/donations/d1#reviews", created_at: now, read: false };
    const FOOD = { id: "f1", kind: "food.completed", title: "“Rotis” reached the people who need it", body: null, link: "/food/donations/d1", created_at: now, read: true };
    const get = vi.spyOn(api, "get").mockImplementation((async (url: string, cfg?: { params?: { category?: string } }) => {
      if (url === "/auth/me") return { data: ME };
      if (url === "/history") return { data: { items: [{ can_rate: true }, { can_rate: false }] } };
      if (url === "/notifications") {
        const c = cfg?.params?.category;
        return { data: { unread: 1, items: c === "reviews" ? [REVIEW] : c === "activity" ? [FOOD] : c === "account" ? [] : [REVIEW, FOOD] } };
      }
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    renderRoute("/notifications", { signedIn: true });

    expect(await screen.findByText("Rate now →")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Your history/ })).toHaveAttribute("href", "/history");
    expect(await screen.findByText("1 waiting for your rating")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Reviews" }));
    await waitFor(() => expect(get).toHaveBeenCalledWith("/notifications", { params: { limit: 100, category: "reviews" } }));
    await waitFor(() => expect(screen.queryByText(/reached the people/)).toBeNull());
    expect(screen.getByText("Rate Annapurna for “Rotis”")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Account" }));
    expect(await screen.findByText("Nothing here yet")).toBeInTheDocument();
  });
});
