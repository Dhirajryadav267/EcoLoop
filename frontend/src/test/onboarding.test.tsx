import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
import type { Me, Options } from "@/types/auth";

import { renderRoute } from "./render";

// Leaflet can't render in jsdom; stand in a button that "places the pin".
vi.mock("@/features/onboarding/LocationPicker", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/onboarding/LocationPicker")>();
  return {
    ...actual,
    LocationPicker: ({ onChange, errors }: { onChange: (v: unknown) => void; errors?: { pin?: string } }) => (
      <div>
        <button
          type="button"
          onClick={() =>
            onChange({ address_line: "12 MG Road", city: "Pune", region: "MH", postal_code: "411001", country: "IN", latitude: 18.52, longitude: 73.87 })
          }
        >
          Place test pin
        </button>
        {errors?.pin && <p>{errors.pin}</p>}
      </div>
    ),
  };
});

const ME: Me = {
  id: "u1",
  email: "asha@example.org",
  email_verified: true,
  roles: [],
  onboarding_completed: false,
  must_change_password: false,
  has_password: false,
  google_linked: true,
  created_at: "2026-12-05T00:00:00Z",
  profile: { full_name: "Asha Rao", phone: null, address_line: null, city: null, region: null, postal_code: null, country: null, latitude: null, longitude: null },
  organizations: [],
  volunteer: null,
};

const OPTIONS: Options = {
  donor_types: [{ value: "individual", label: "Individual / household" }, { value: "restaurant", label: "Restaurant" }],
  food_categories: [{ value: "cooked_meals", label: "Cooked meals" }, { value: "bakery", label: "Bakery" }],
  ewaste_categories: [{ value: "laptops", label: "Laptops" }],
  vehicle_types: [{ value: "bicycle", label: "Bicycle" }],
  weekdays: [{ value: "sat", label: "Sat" }],
};

function mockGets(me: Me = ME) {
  vi.spyOn(api, "get").mockImplementation((async (url: string) => {
    if (url === "/auth/me") return { data: me };
    if (url === "/meta/options") return { data: OPTIONS };
    if (url === "/auth/providers") return { data: { google: true, password_reset_email: true } };
    throw new AxiosError("unexpected GET " + url);
  }) as typeof api.get);
}

const next = () => userEvent.click(screen.getByRole("button", { name: /Continue/ }));

describe("onboarding wizard", () => {
  it("walks a Google user through every step and submits one complete payload", async () => {
    mockGets();
    const post = vi.fn(async () => ({ data: { ...ME, onboarding_completed: true, roles: ["citizen"] } }) as AxiosResponse);
    renderRoute("/onboarding", { signedIn: true, post });

    // About you: phone is required.
    expect(await screen.findByRole("heading", { name: "About you" })).toBeInTheDocument();
    await next();
    expect(screen.getByText(/Enter a phone number/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Phone number"), "+91 98765 43210");
    await next();

    // Password (Google user, no password yet): skippable.
    expect(screen.getByRole("heading", { name: "Password" })).toBeInTheDocument();
    await next();
    expect(screen.getByText(/at least 8 characters/)).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText(/Skip for now/));
    await next();

    // Location: a pin is required.
    expect(screen.getByRole("heading", { name: "Location" })).toBeInTheDocument();
    await next();
    expect(screen.getByText(/Place the pin on the map/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Place test pin" }));
    await next();

    // Roles.
    await next();
    expect(screen.getByText("Choose at least one.")).toBeInTheDocument();
    await userEvent.click(screen.getByText("Citizen"));
    await next();

    // Review (citizens need no extra details) and submit.
    expect(screen.getByRole("heading", { name: "Review" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Finish setup" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/auth/onboarding", expect.anything()));
    const body = (post.mock.calls[0] as unknown[])[1] as Record<string, unknown>;
    expect(body).toMatchObject({
      full_name: "Asha Rao",
      phone: "+91 98765 43210",
      password: null,
      roles: ["citizen"],
      location: { city: "Pune", country: "IN", latitude: 18.52, longitude: 73.87 },
    });
  });

  it("requires NGO details before review", async () => {
    mockGets({ ...ME, has_password: true, profile: { ...ME.profile!, phone: "+91 98765 43210" } });
    renderRoute("/onboarding", { signedIn: true });

    await screen.findByRole("heading", { name: "About you" });
    await next(); // about (prefilled)
    await userEvent.click(screen.getByRole("button", { name: "Place test pin" }));
    await next(); // location
    await userEvent.click(screen.getByText("NGO"));
    await next(); // roles → details

    expect(await screen.findByRole("heading", { name: "Details" })).toBeInTheDocument();
    await next();
    expect(screen.getByText("Enter the organization's name.")).toBeInTheDocument();
    expect(screen.getByText("This is needed for verification.")).toBeInTheDocument();
    expect(screen.getByText("Choose at least one category.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Review" })).not.toBeInTheDocument();
  });
});
