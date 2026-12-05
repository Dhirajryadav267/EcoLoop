import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
import type { Me } from "@/types/auth";

import { renderRoute } from "./render";

vi.mock("@/features/onboarding/LocationPicker", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/onboarding/LocationPicker")>()),
  LocationPicker: () => <div />,
}));

const PENDING: Me = {
  id: "u1", email: "first@example.org", email_verified: true, roles: [], onboarding_completed: false,
  must_change_password: false, has_password: false, google_linked: true, created_at: "2026-12-05T00:00:00Z",
  profile: null, organizations: [], volunteer: null,
};

function setup(me: Me) {
  vi.spyOn(api, "get").mockImplementation((async (url: string) => {
    if (url === "/auth/me") return { data: me };
    if (url === "/notifications") return { data: { items: [], unread: 0 } };
    if (url === "/meta/options") return { data: { roles: [], ngo_kinds: [], business_kinds: [], recycler_kinds: [], vehicle_types: [] } };
    throw new AxiosError("unexpected GET " + url, "404");
  }) as typeof api.get);
  const post = vi.fn(async (url: string) => {
    if (url === "/auth/logout") return { data: null } as AxiosResponse;
    throw new AxiosError("unexpected POST " + url);
  });
  return post;
}

describe("switching accounts before setup is finished", () => {
  it("lets the user sign out from the sign-in page instead of trapping them", async () => {
    const post = setup(PENDING);
    renderRoute("/login", { signedIn: true, post: post as never });

    expect(await screen.findByRole("heading", { name: "You're still signed in" })).toBeInTheDocument();
    expect(screen.getByText("first@example.org")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Sign out and use another account/ }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/auth/logout", undefined));
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("offers a different account from the onboarding page", async () => {
    const post = setup(PENDING);
    renderRoute("/onboarding", { signedIn: true, post: post as never });

    await userEvent.click(await screen.findByRole("button", { name: /Use a different account/ }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/auth/logout", undefined));
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("still sends finished accounts from the sign-in page to the app", async () => {
    setup({ ...PENDING, onboarding_completed: true, roles: ["citizen"] });
    renderRoute("/login", { signedIn: true });
    expect(await screen.findByRole("heading", { name: "Live near you" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "You're still signed in" })).toBeNull();
  });

  it("skips setup when the server says the account is already set up", async () => {
    // The browser still thinks setup is pending; the server knows better.
    let calls = 0;
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") {
        calls += 1;
        return { data: calls === 1 ? PENDING : { ...PENDING, onboarding_completed: true, roles: ["citizen"] } };
      }
      if (url === "/notifications") return { data: { items: [], unread: 0 } };
      if (url === "/meta/options") return { data: { roles: [], ngo_kinds: [], business_kinds: [], recycler_kinds: [], vehicle_types: [] } };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    renderRoute("/onboarding", { signedIn: true });
    expect(await screen.findByRole("heading", { name: "Live near you" })).toBeInTheDocument();
  });
});
