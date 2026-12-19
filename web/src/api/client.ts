import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type Topic = Schemas["Topic"];
export type TopicDetail = Schemas["TopicDetail"];
export type Job = Schemas["Job"];
export type Problem = Schemas["Problem"];

const TOKEN_KEY = "mediaforge.token";

// The token lives in sessionStorage: it survives reloads but not closing the tab, and is
// never written to localStorage or cookies. The API only listens on loopback.
export const tokenStore = {
  get: (): string | null => sessionStorage.getItem(TOKEN_KEY),
  set: (t: string) => sessionStorage.setItem(TOKEN_KEY, t),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(public readonly problem: Problem) {
    super(problem.detail ?? problem.title);
  }
}

const auth: Middleware = {
  onRequest({ request }) {
    const t = tokenStore.get();
    if (t) request.headers.set("Authorization", `Bearer ${t}`);
    return request;
  },
};

export function makeClient(baseUrl = "", fetchImpl?: typeof fetch) {
  // Resolve fetch at call time so tests (and polyfills) can replace it after import.
  const c = createClient<paths>({
    baseUrl: baseUrl || globalThis.location?.origin || "",
    fetch: (req: Request) => (fetchImpl ?? globalThis.fetch)(req),
  });
  c.use(auth);
  return c;
}

export const api = makeClient();

/** A fresh key per user action; a retried request of the same action reuses it. */
export function idempotencyKey(): string {
  return `studio-${crypto.randomUUID()}`;
}

/** Unwraps an openapi-fetch result, raising the RFC 9457 problem as ApiError. */
export function unwrap<T>(r: { data?: T; error?: unknown; response: Response }): T {
  if (r.error !== undefined || r.data === undefined) {
    const p = (r.error ?? {}) as Partial<Problem>;
    throw new ApiError({
      type: p.type ?? "about:blank",
      title: p.title ?? r.response.statusText,
      status: p.status ?? r.response.status,
      code: p.code ?? "UNKNOWN",
      detail: p.detail ?? null,
      retryable: p.retryable ?? false,
    } as Problem);
  }
  return r.data;
}

export function formatMoney(m: { amount_minor: number; currency: string }): string {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: m.currency }).format(m.amount_minor / 100);
}

/** Unknown stays visibly unknown; it is never shown as zero (acceptance 1.2). */
export function formatScore(v: number | null | undefined): string {
  return v === null || v === undefined ? "unknown" : v.toFixed(1);
}
