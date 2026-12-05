import { fireEvent, screen, waitFor } from "@testing-library/react";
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
vi.mock("@/components/MapView", () => ({ MapView: () => <div>map</div> }));

const LOC = { address_line: "12 MG Road", city: "Pune", region: "MH", postal_code: "411001", country: "IN", latitude: 18.52, longitude: 73.87 };
const CITIZEN: Me = {
  id: "c1", email: "c@example.org", email_verified: true, roles: ["citizen"], onboarding_completed: true,
  must_change_password: false, has_password: true, google_linked: false, created_at: "2026-12-05T00:00:00Z",
  profile: { full_name: "Meera", phone: "+91 98765 43210", ...LOC }, organizations: [], volunteer: null,
};

describe("new e-waste request", () => {
  it("uploads a photo, shows the suggestion as a hint, and submits the user's own choice", async () => {
    vi.spyOn(api, "get").mockImplementation((async (url: string) => {
      if (url === "/auth/me") return { data: CITIZEN };
      if (url === "/ewaste/categories") return { data: [
        { slug: "laptops", label: "Laptops", description: null },
        { slug: "tablets", label: "Tablets", description: "Tablets and e-readers." },
      ] };
      throw new AxiosError("unexpected GET " + url, "404");
    }) as typeof api.get);
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 200 })));
    const post = vi.fn(async (url: string) => {
      if (url === "/uploads") return { data: { file_id: "f1", upload_url: "https://storage.test/upload/x?token=t" } } as AxiosResponse;
      if (url === "/uploads/f1/complete") return { data: { file_id: "f1", url: "https://storage.test/view/x" } } as AxiosResponse;
      if (url === "/ewaste/classify") return { data: {
        prediction_id: "p1", status: "ok", provider: "nvidia", model_version: "nvidia/vision", predicted_category: "tablets",
        confidence: 0.82, top: [{ category: "tablets", label: "Tablets", likelihood: 0.82 }, { category: "laptops", label: "Laptops", likelihood: 0.15 }],
        requires_manual_selection: false, threshold: 0.6, message: "Suggested from your photo. Please check it and correct it if needed.",
      } } as AxiosResponse;
      if (url === "/ewaste/requests") return { data: { id: "r1", status: "user_confirmed", items: [], timeline: [] } } as unknown as AxiosResponse;
      throw new AxiosError("unexpected POST " + url);
    });
    renderRoute("/ewaste/requests/new", { signedIn: true, post: post as never });

    expect(await screen.findByLabelText("Take a photo")).toHaveAttribute("capture", "environment");
    const input = (await screen.findByLabelText("Choose from gallery")) as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File([new Uint8Array(100)], "tab.png", { type: "image/png" })] } });

    expect(await screen.findByText(/Suggested from your photo/)).toBeInTheDocument();
    expect(screen.getByText(/not a measured accuracy/)).toBeInTheDocument();
    // Confident suggestion is pre-selected…
    expect(screen.getByLabelText("Category (your choice)")).toHaveValue("tablets");
    // …but the user corrects it.
    await userEvent.click(screen.getByRole("button", { name: "Laptops · 15%" }));
    expect(screen.getByLabelText("Category (your choice)")).toHaveValue("laptops");

    await userEvent.click(screen.getByRole("button", { name: /Continue to choose a recycler/ }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/ewaste/requests", expect.anything()));
    const body = (post.mock.calls.find((c) => c[0] === "/ewaste/requests") as unknown as [string, Record<string, any>])[1]; // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(body.items[0]).toMatchObject({ photo_file_id: "f1", prediction_id: "p1", confirmed_category: "laptops", quantity: 1 });
    expect(body.pickup_location).toMatchObject({ city: "Pune" });
    vi.unstubAllGlobals();
  });
});
