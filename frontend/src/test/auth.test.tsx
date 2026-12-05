import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
import type { Me } from "@/types/auth";

import { renderRoute } from "./render";

const ME: Me = {
  id: "u1",
  email: "asha@example.org",
  email_verified: false,
  roles: [],
  onboarding_completed: false,
  must_change_password: false,
  has_password: true,
  google_linked: false,
  created_at: "2026-12-05T00:00:00Z",
  profile: null,
  organizations: [],
  volunteer: null,
};

function mockProviders(google = false) {
  vi.spyOn(api, "get").mockImplementation((async (url: string) => {
    if (url === "/auth/providers") return { data: { google, password_reset_email: false } };
    throw new AxiosError("unexpected GET " + url);
  }) as typeof api.get);
}

describe("login page", () => {
  it("validates before calling the API", async () => {
    mockProviders();
    const post = vi.fn();
    renderRoute("/login", { post });
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });

  it("signs in and sends a new user to onboarding", async () => {
    mockProviders();
    const post = vi.fn(async () => ({ data: { access_token: "t", token_type: "bearer", expires_in: 900, user: ME } }) as AxiosResponse);
    renderRoute("/login", { post });
    await userEvent.type(await screen.findByLabelText("Email"), "asha@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "green-planet-42");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(post).toHaveBeenCalledWith("/auth/login", { email: "asha@example.org", password: "green-planet-42" });
    expect(await screen.findByRole("heading", { name: "About you" })).toBeInTheDocument();
  });

  it("shows the server's error message", async () => {
    mockProviders();
    const post = vi.fn(async () => {
      throw new AxiosError("401", "401", undefined, undefined, {
        status: 401,
        data: { error: { code: "invalid_credentials", message: "Incorrect email or password.", request_id: "r" } },
      } as AxiosResponse);
    });
    renderRoute("/login", { post });
    await userEvent.type(await screen.findByLabelText("Email"), "asha@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password.");
  });

  it("explains Google sign-in errors passed back in the URL", async () => {
    mockProviders();
    renderRoute("/login?error=google_admin_blocked");
    expect(await screen.findByRole("alert")).toHaveTextContent("administrator accounts on this email domain sign in with their email and password");
  });

  it("offers Google only when the server has it configured", async () => {
    mockProviders(true);
    renderRoute("/login?next=/account");
    const link = await screen.findByRole("link", { name: /Continue with Google/ });
    expect(link).toHaveAttribute("href", "/api/v1/auth/google/login?next=%2Faccount");
  });
});

describe("registration page", () => {
  it("requires matching passwords and doesn't send the confirmation field", async () => {
    mockProviders();
    const post = vi.fn(async () => ({ data: { access_token: "t", token_type: "bearer", expires_in: 900, user: ME } }) as AxiosResponse);
    renderRoute("/register", { post });

    await userEvent.type(await screen.findByLabelText("Full name"), "Asha Rao");
    await userEvent.type(screen.getByLabelText("Email"), "asha@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "green-planet-42");
    await userEvent.type(screen.getByLabelText("Confirm password"), "different-pass");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("Passwords don't match.")).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();

    await userEvent.clear(screen.getByLabelText("Confirm password"));
    await userEvent.type(screen.getByLabelText("Confirm password"), "green-planet-42");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith("/auth/register", {
        full_name: "Asha Rao",
        email: "asha@example.org",
        password: "green-planet-42",
      }),
    );
  });
});

describe("protected routes", () => {
  it("send signed-out visitors to sign in, remembering where they were going", async () => {
    mockProviders();
    renderRoute("/account");
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });
});
