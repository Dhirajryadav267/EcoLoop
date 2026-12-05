import { screen } from "@testing-library/react";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
import type { Me } from "@/types/auth";
import type { ServicesHealth } from "@/types/health";

import { renderRoute } from "./render";

const ok = { status: "ok", detail: null } as const;
const off = (detail: string) => ({ status: "not_configured", detail }) as const;

const HEALTH: ServicesHealth = {
  configuration: ok,
  database: ok,
  database_backend: "postgresql",
  storage: ok,
  google_oauth: off("Google Sign-In is off."),
  nvidia_ai: off("AI assistance is off."),
  email: off("Email is off."),
  geocoding: ok,
  routing: off("Routing is off."),
};

const ADMIN: Me = {
  id: "a1", email: "admin@example.org", email_verified: true, roles: ["admin"], onboarding_completed: true,
  must_change_password: false, has_password: true, google_linked: false, created_at: "2026-12-05T00:00:00Z",
  profile: null, organizations: [], volunteer: null,
};
const CITIZEN: Me = { ...ADMIN, id: "c1", email: "c@example.org", roles: ["citizen"] };

function mockGets(me: Me, health: () => Promise<unknown>) {
  vi.spyOn(api, "get").mockImplementation((async (url: string) => {
    if (url === "/auth/me") return { data: me };
    if (url === "/notifications") return { data: { items: [], unread: 0 } };
    if (url === "/health/services") return health();
    throw new AxiosError("unexpected GET " + url, "404");
  }) as typeof api.get);
}

describe("landing page", () => {
  it("shows the headline, both module pages and in-page sections", async () => {
    renderRoute("/");
    expect(screen.getByRole("heading", { level: 1, name: /Turn Waste Into Opportunity\./ })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Donate Surplus Food/ })[0]).toHaveAttribute("href", "/food-rescue");
    expect(screen.getAllByRole("link", { name: /Recycle E-Waste/ })[0]).toHaveAttribute("href", "/e-waste");
    for (const id of ["how-it-works", "impact", "faq"]) {
      expect(document.getElementById(id)).not.toBeNull();
    }
  });

  it("does not show status or API documentation to visitors", () => {
    renderRoute("/");
    expect(screen.queryByRole("link", { name: /status/i })).toBeNull();
    expect(screen.queryByRole("link", { name: /API/ })).toBeNull();
  });
});

describe("module pages", () => {
  it("offers guests an account or sign-in on the food page", async () => {
    renderRoute("/food-rescue");
    expect(screen.getByRole("heading", { level: 1, name: /Your surplus food/ })).toBeInTheDocument();
    const create = await screen.findAllByRole("link", { name: /Create account to donate/ });
    expect(create[0]).toHaveAttribute("href", "/register?next=%2Ffood%2Fdonations%2Fnew");
    expect(screen.getAllByRole("link", { name: /Sign in/ }).some((a) => a.getAttribute("href") === "/login?next=%2Ffood%2Fdonations%2Fnew")).toBe(true);
  });

  it("offers guests an account on the e-waste page", async () => {
    renderRoute("/e-waste");
    const create = await screen.findAllByRole("link", { name: /Create account to recycle/ });
    expect(create[0]).toHaveAttribute("href", "/register?next=%2Fewaste%2Frequests%2Fnew");
  });
});

describe("status page", () => {
  it("lists each service with its live status for admins", async () => {
    mockGets(ADMIN, async () => ({ data: HEALTH }));
    renderRoute("/status", { signedIn: true });

    expect(await screen.findByText("Database")).toBeInTheDocument();
    expect(screen.getAllByText("Operational")).toHaveLength(4);
    expect(screen.getAllByText("Not enabled")).toHaveLength(4);
    expect(screen.getByText("AI assistance is off.")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/health/services");
  });

  it("shows the server's error message when the check fails", async () => {
    const err = new AxiosError("fail", "ERR_BAD_RESPONSE", undefined, undefined, {
      status: 500,
      data: { error: { code: "internal_error", message: "An unexpected error occurred.", request_id: "r1" } },
    } as AxiosResponse);
    mockGets(ADMIN, async () => { throw err; });
    renderRoute("/status", { signedIn: true });

    expect(await screen.findByText("An unexpected error occurred.")).toBeInTheDocument();
  });

  it("is not available to non-admins", async () => {
    mockGets(CITIZEN, async () => ({ data: HEALTH }));
    renderRoute("/status", { signedIn: true });
    expect(await screen.findByRole("heading", { name: "No access" })).toBeInTheDocument();
    expect(api.get).not.toHaveBeenCalledWith("/health/services");
  });

  it("asks visitors to sign in", async () => {
    renderRoute("/status");
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });
});

describe("routing", () => {
  it("renders a not-found page for unknown paths", () => {
    renderRoute("/no-such-page");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });
});
