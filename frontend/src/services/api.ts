import axios, { AxiosError } from "axios";

/** API error envelope returned by every EcoLoop endpoint. */
export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    request_id: string | null;
    fields?: { loc: (string | number)[]; msg: string; type: string }[];
  };
}

// Same origin on Vercel (and via the Vite proxy in development), so a
// relative base URL works everywhere. No secrets ever live in frontend code.
export const api = axios.create({
  baseURL: "/api/v1",
  timeout: 15_000,
  headers: { "Content-Type": "application/json" },
});

/** Human-readable message for any error thrown by an API call. */
export function errorMessage(err: unknown): string {
  if (err instanceof AxiosError) {
    const body = err.response?.data as Partial<ApiErrorBody> | undefined;
    if (body?.error?.message) return body.error.message;
    if (err.code === AxiosError.ECONNABORTED) return "The server took too long to respond.";
    if (!err.response) return "Could not reach the EcoLoop server.";
    return `Request failed (${err.response.status}).`;
  }
  return "Something went wrong.";
}
