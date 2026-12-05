import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/services/api";
import type { Me } from "@/types/auth";

import { renderRoute } from "./render";

vi.mock("@/features/onboarding/LocationPicker", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/onboarding/LocationPicker")>();
  return { ...actual, LocationPicker: () => <div>map</div> };
});

const LOC = { address_line: "12 MG Road", city: "Pune", region: "MH", postal_code: "411001", country: "IN", latitude: 18.52, longitude: 73.87 };
const DONOR: Me = {
  id: "u1", email: "d@example.org", email_verified: true, roles: ["food_donor"], onboarding_completed: true,
  must_change_password: false, has_password: true, google_linked: false, created_at: "2026-12-05T00:00:00Z",
  profile: { full_name: "Ravi", phone: "+91 98765 43210", ...LOC }, organizations: [], volunteer: null,
};

function mockGets() {
  vi.spyOn(api, "get").mockImplementation((async (url: string) => {
    if (url === "/auth/me") return { data: DONOR };
    if (url === "/food/categories") return { data: [{ slug: "cooked_meals", label: "Cooked meals" }] };
    throw new AxiosError("unexpected GET " + url, "404");
  }) as typeof api.get);
}

describe("listing assistant", () => {
  it("fills only empty fields and lists the questions it can't answer", async () => {
    mockGets();
    const post = vi.fn(async () => ({ data: {
      source: "ai", title: "Veg biryani", description: "Veg biryani from a lunch buffet.", category: "cooked_meals", diet: "veg",
      quantity: 40, quantity_unit: "plates", missing: ["prepared_at"], questions: ["When was the food prepared?"], notice: null,
      disclaimer: "Suggestions only.",
    } }) as AxiosResponse);
    renderRoute("/food/donations/new", { signedIn: true, post: post as never });

    await userEvent.type(await screen.findByLabelText("Title"), "My own title");
    await userEvent.type(screen.getByLabelText(/Describe it in your own words/), "Leftover veg biryani, about 40 plates");
    await userEvent.click(screen.getByRole("button", { name: /Fill the form from this/ }));

    expect(await screen.findByText(/Filled: description, category, diet, quantity\./)).toBeInTheDocument();
    expect(screen.getByLabelText("Title")).toHaveValue("My own title"); // not overwritten
    expect(screen.getByLabelText("Quantity")).toHaveValue(40);
    expect(screen.getByText("When was the food prepared?")).toBeInTheDocument();
  });
});

describe("assistant widget", () => {
  it("sends the conversation and shows the answer", async () => {
    mockGets();
    const post = vi.fn(async () => ({ data: { answer: "Go to Dashboard → Donate surplus food.", source: "ai" } }) as AxiosResponse);
    renderRoute("/dashboard", { signedIn: true, post: post as never });
    await userEvent.click(await screen.findByRole("button", { name: /Ask EcoLoop/ }));
    await userEvent.type(screen.getByLabelText("Your question"), "How do I donate?");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Go to Dashboard → Donate surplus food.")).toBeInTheDocument();
    await waitFor(() => expect(post).toHaveBeenCalledWith("/ai/assistant", { messages: [{ role: "user", content: "How do I donate?" }] }));
  });
});
