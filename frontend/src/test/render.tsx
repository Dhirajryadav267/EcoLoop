import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { AxiosError } from "axios";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";

import { AppRoutes } from "@/app/App";
import { AuthProvider } from "@/features/auth/AuthProvider";
import { api } from "@/services/api";

/** Render a route with all providers. By default the visitor is signed out
 * (session restore fails); `signedIn` restores a session (mock GET /auth/me
 * yourself). Pass `post` to control other POST responses. */
export function renderRoute(
  path: string,
  opts: { post?: (url: string, body?: unknown) => Promise<unknown>; signedIn?: boolean } = {},
) {
  vi.spyOn(api, "post").mockImplementation(((url: string, body?: unknown) => {
    if (url === "/auth/refresh") {
      return opts.signedIn
        ? Promise.resolve({ data: { access_token: "test-token" } })
        : Promise.reject(new AxiosError("no session", "401"));
    }
    if (opts.post) return opts.post(url, body);
    return Promise.reject(new AxiosError("unexpected POST " + url));
  }) as typeof api.post);

  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}
