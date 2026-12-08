import type { Problem } from "./types";

export const API_BASE = "/api/v1";

/** Mock API (MSW in the browser) is on unless VITE_API_MOCK=false. */
export const USE_MOCK_API = import.meta.env.VITE_API_MOCK !== "false";

/**
 * In mock mode each browser tab keeps its own session so a presenter can run the lead and an associate
 * side by side. The live backend uses an httpOnly cookie instead and ignores this header.
 */
const MOCK_SESSION_KEY = "g10x.mock.session";
/** Dev only: survives refresh in this tab, cleared when the tab closes — so Vite restarts do not inherit yesterday's cookie. */
const TAB_AUTH_KEY = "g10x.auth.tab";

export function markTabAuthenticated() {
  sessionStorage.setItem(TAB_AUTH_KEY, "1");
}

export function clearTabAuthenticated() {
  sessionStorage.removeItem(TAB_AUTH_KEY);
}

function isTabAuthenticated() {
  return sessionStorage.getItem(TAB_AUTH_KEY) === "1";
}

/** Drop any persisted backend/mock session unless this tab explicitly signed in (development builds only). */
export async function ensureDevSignedOutUnlessTabAuth() {
  if (!import.meta.env.DEV || isTabAuthenticated()) return;
  setMockSessionToken(null);
  try {
    await api<void>("/auth/logout", { method: "POST" });
  } catch {
    /* no cookie yet, or CSRF edge case — still treat as signed out in the UI */
  }
}

export function setMockSessionToken(token: string | null) {
  if (token) sessionStorage.setItem(MOCK_SESSION_KEY, token);
  else sessionStorage.removeItem(MOCK_SESSION_KEY);
}

function readCookie(name: string): string | null {
  const m = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return m?.[1] ? decodeURIComponent(m[1]) : null;
}

export class ApiError extends Error {
  readonly problem: Problem;
  constructor(problem: Problem) {
    super(problem.detail || problem.title);
    this.problem = problem;
  }
  get code() {
    return this.problem.code;
  }
  get status() {
    return this.problem.status;
  }
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH";
  body?: unknown;
  idempotencyKey?: string;
  signal?: AbortSignal;
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const method = opts.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") {
    const csrf = readCookie("csrf_token");
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;
  if (USE_MOCK_API) {
    const token = sessionStorage.getItem(MOCK_SESSION_KEY);
    if (token) headers["X-Mock-Session"] = token;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      credentials: "same-origin",
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
      signal: opts.signal,
    });
  } catch {
    throw new ApiError({
      code: "NETWORK",
      title: "Network error",
      detail: "We could not reach the server.",
      request_id: "-",
      status: 0,
    });
  }

  const requestId = res.headers.get("X-Request-ID") ?? "-";
  if (!res.ok) {
    let problem: Problem;
    try {
      const body = (await res.json()) as Partial<Problem>;
      problem = {
        code: body.code ?? `HTTP_${res.status}`,
        title: body.title ?? res.statusText,
        detail: body.detail ?? "",
        request_id: body.request_id ?? requestId,
        status: res.status,
        extra: body.extra,
      };
    } catch {
      problem = { code: `HTTP_${res.status}`, title: res.statusText, detail: "", request_id: requestId, status: res.status };
    }
    throw new ApiError(problem);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
