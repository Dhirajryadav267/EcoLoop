import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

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
  timeout: 20_000,
  headers: { "Content-Type": "application/json" },
  withCredentials: true,
});

// --- Access token: memory only (never localStorage), renewed via the
// HttpOnly refresh cookie. ------------------------------------------------
let accessToken: string | null = null;
let onSessionLost: (() => void) | null = null;
let refreshing: Promise<string | null> | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function setSessionLostHandler(handler: (() => void) | null) {
  onSessionLost = handler;
}

/** One refresh at a time; concurrent callers share the same request. */
export function refreshAccessToken(): Promise<string | null> {
  refreshing ??= api
    .post<{ access_token: string }>("/auth/refresh", undefined, { _skipAuthRetry: true } as never)
    .then((res) => {
      setAccessToken(res.data.access_token);
      return res.data.access_token;
    })
    .catch(() => {
      setAccessToken(null);
      return null;
    })
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

// --- Live sync -----------------------------------------------------------------------------
// After any successful change (POST/PUT/PATCH/DELETE) every page's data is
// refreshed, so the result shows up everywhere at once without a reload.
let onDataChanged: (() => void) | null = null;
let changeTimer: ReturnType<typeof setTimeout> | null = null;
const NO_SYNC = ["/auth/refresh", "/auth/token", "/auth/logout", "/notifications", "/ai/", "/geo/", "/uploads", "/assistant"];

export function setDataChangedHandler(handler: (() => void) | null) {
  onDataChanged = handler;
}

api.interceptors.response.use((res) => {
  const method = (res.config.method ?? "get").toLowerCase();
  const url = res.config.url ?? "";
  if (onDataChanged && !["get", "head", "options"].includes(method) && !NO_SYNC.some((p) => url.startsWith(p))) {
    if (changeTimer) clearTimeout(changeTimer);
    changeTimer = setTimeout(() => { changeTimer = null; onDataChanged?.(); }, 50);
  }
  return res;
});

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean; _skipAuthRetry?: boolean };

api.interceptors.response.use(undefined, async (error: AxiosError<ApiErrorBody>) => {
  const config = error.config as RetriableConfig | undefined;
  const isAuthEndpoint = config?.url?.startsWith("/auth/") && !config.url.startsWith("/auth/me");
  if (error.response?.status === 401 && config && !config._retried && !config._skipAuthRetry && !isAuthEndpoint) {
    config._retried = true;
    const token = await refreshAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
      return api.request(config);
    }
    onSessionLost?.();
  }
  return Promise.reject(error);
});

export function errorCode(err: unknown): string | null {
  if (err instanceof AxiosError) return (err.response?.data as Partial<ApiErrorBody>)?.error?.code ?? null;
  return null;
}

/** Human-readable message for any error thrown by an API call. */
export function errorMessage(err: unknown): string {
  if (err instanceof AxiosError) {
    const body = err.response?.data as Partial<ApiErrorBody> | undefined;
    if (body?.error?.code === "validation_error" && body.error.fields?.length) {
      return body.error.fields[0].msg.replace(/^Value error, /, "");
    }
    if (body?.error?.message) return body.error.message;
    if (err.code === AxiosError.ECONNABORTED) return "The server took too long to respond.";
    if (!err.response) return "Could not reach the EcoLoop server.";
    return `Request failed (${err.response.status}).`;
  }
  return "Something went wrong.";
}
