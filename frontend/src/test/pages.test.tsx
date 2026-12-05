import { screen } from "@testing-library/react";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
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

describe("landing page", () => {
  it("shows the headline and both module actions", () => {
    renderRoute("/");
    expect(screen.getByRole("heading", { level: 1, name: "Turn Waste Into Opportunity." })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Donate Surplus Food/ })).toHaveAttribute("href", "/#food-rescue");
    expect(screen.getByRole("link", { name: /Recycle E-Waste/ })).toHaveAttribute("href", "/#e-waste");
    // Every in-page anchor the page links to must exist.
    for (const id of ["food-rescue", "e-waste", "how-it-works"]) {
      expect(document.getElementById(id)).not.toBeNull();
    }
  });
});

describe("status page", () => {
  it("lists each service with its live status", async () => {
    vi.spyOn(api, "get").mockResolvedValue({ data: HEALTH } as AxiosResponse);
    renderRoute("/status");

    expect(screen.getByRole("status")).toHaveTextContent("Checking services");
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
    vi.spyOn(api, "get").mockRejectedValue(err);
    renderRoute("/status");

    expect(await screen.findByRole("alert")).toHaveTextContent("An unexpected error occurred.");
  });
});

describe("routing", () => {
  it("renders a not-found page for unknown paths", () => {
    renderRoute("/no-such-page");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });
});
