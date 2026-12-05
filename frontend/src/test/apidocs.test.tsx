import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
import type { Me } from "@/types/auth";

import { renderRoute } from "./render";

const ADMIN: Me = {
  id: "a1", email: "admin@example.org", email_verified: true, roles: ["admin"], onboarding_completed: true,
  must_change_password: false, has_password: true, google_linked: false, created_at: "2026-12-05T00:00:00Z",
  profile: null, organizations: [], volunteer: null,
};

function mockGets(me: Me) {
  vi.spyOn(api, "get").mockImplementation((async (url: string) => {
    if (url === "/auth/me") return { data: me };
    if (url === "/notifications") return { data: { items: [], unread: 0 } };
    throw new AxiosError("unexpected GET " + url, "404");
  }) as typeof api.get);
}

describe("API documentation page", () => {
  it("shows the docs inside the app and gets a token with email and password", async () => {
    mockGets(ADMIN);
    const post = vi.fn(async (url: string, _body?: unknown) => {
      if (url === "/auth/token") return { data: { access_token: "tok-123", token_type: "bearer", expires_in: 900 } } as AxiosResponse;
      throw new AxiosError("unexpected POST " + url);
    });
    renderRoute("/admin/api-docs", { signedIn: true, post: post as never });

    expect(await screen.findByTitle("EcoLoop API documentation")).toHaveAttribute("src", "/api/docs");
    expect(screen.getByRole("heading", { name: "How to get an HTTP bearer token" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "API documentation" })).toHaveAttribute("href", "/admin/api-docs");

    await userEvent.type(screen.getByLabelText("Email"), "api@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "secret-pass-1");
    await userEvent.click(screen.getByRole("button", { name: "Get token" }));

    expect(await screen.findByLabelText("Access token")).toHaveValue("tok-123");
    expect(screen.getByText(/valid for 15 minutes/)).toBeInTheDocument();
    const body = post.mock.calls[0][1] as URLSearchParams;
    expect(body.get("username")).toBe("api@example.org");
  });

  it("is for admins only", async () => {
    mockGets({ ...ADMIN, roles: ["citizen"] });
    renderRoute("/admin/api-docs", { signedIn: true });
    expect(await screen.findByRole("heading", { name: "No access" })).toBeInTheDocument();
  });
});
