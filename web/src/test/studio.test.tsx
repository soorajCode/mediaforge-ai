import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { formatScore, tokenStore } from "../api/client";

const brand = { id: "b1", name: "Engineering Unseen", niche: "n", audience: "a", languages: ["en"], pillars: [],
  tone: null, timezone: "Asia/Kolkata", editorial_policy: null, score_weights: {}, paused: false, created_at: "2026-12-19T00:00:00Z" };
const score = { id: "s1", weights: { demand: 0.25, evergreen: 0.2 }, components: { demand: null, evergreen: 80 },
  component_sources: { evergreen: "manual" }, total: 65, coverage: 0.44, effective_total: 65, explanation: "demand unknown",
  override_total: null, override_reason: null, override_by: null, created_at: "2026-12-19T00:00:00Z" };
const topic = { id: "t1", brand_id: "b1", title: "Why bridges sway", angle: null, pillar: "civil", origin: "manual",
  status: "candidate", version: 1, duplicate_of_id: null, score, similar_topics: [], allowed_transitions: ["approved", "rejected", "archived"],
  created_at: "2026-12-19T00:00:00Z" };

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function routes(overrides: Record<string, () => Response> = {}) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const req = input instanceof Request ? input : new Request(String(input));
    const url = new URL(req.url);
    const key = `${req.method} ${url.pathname}`;
    if (overrides[key]) return overrides[key]();
    if (key === "GET /api/v1/health") return json({ status: "ok", mode: "mock", version: "0.1.0" });
    if (key === "GET /api/v1/brands") return json({ items: [brand], page: { next_cursor: null } });
    if (key === "GET /api/v1/brands/b1/topics") return json({ items: [topic], page: { next_cursor: null } });
    if (key === "GET /api/v1/topics/t1") return json({ ...topic, evidence: [] });
    return json({ type: "about:blank", title: "Not Found", status: 404, code: "NOT_FOUND" }, 404);
  });
}

function renderApp() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><App /></QueryClientProvider>);
}

describe("Studio", () => {
  beforeEach(() => sessionStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it("asks for a token first and keeps it only in sessionStorage", () => {
    renderApp();
    fireEvent.change(screen.getByLabelText("API token"), { target: { value: "mf_secret" } });
    vi.stubGlobal("fetch", routes());
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(tokenStore.get()).toBe("mf_secret");
    expect(localStorage.getItem("mediaforge.token")).toBeNull();
  });

  it("shows the backlog with unknown components as unknown, never zero, and sends the bearer token", async () => {
    tokenStore.set("mf_secret");
    const fetchMock = routes();
    vi.stubGlobal("fetch", fetchMock);
    renderApp();
    expect(await screen.findByText("Why bridges sway")).toBeInTheDocument();
    expect(screen.getByText("Mock mode: no real provider calls")).toBeInTheDocument();
    const sent = fetchMock.mock.calls.map(([r]) => (r as Request).headers.get("Authorization"));
    expect(sent.every((h) => h === "Bearer mf_secret")).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "Why bridges sway" }));
    const panel = await screen.findByRole("complementary");
    const demandRow = (await within(panel).findByText("demand")).closest("tr")!;
    expect(within(demandRow).getByText("unknown")).toBeInTheDocument();
    expect(within(demandRow).queryByText("0.0")).toBeNull();
  });

  it("requires a reason before an override can be saved", async () => {
    tokenStore.set("mf_secret");
    vi.stubGlobal("fetch", routes());
    renderApp();
    fireEvent.click(await screen.findByRole("button", { name: "Why bridges sway" }));
    const save = await screen.findByRole("button", { name: "Save override" });
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Reason/), { target: { value: "Seasonal spike expected" } });
    expect(save).toBeEnabled();
  });

  it("offers to re-enter the token when the API answers 401", async () => {
    tokenStore.set("mf_bad");
    vi.stubGlobal("fetch", routes({
      "GET /api/v1/brands": () => json({ type: "about:blank", title: "Unauthorized", status: 401, code: "UNAUTHORIZED" }, 401),
    }));
    renderApp();
    expect(await screen.findByText(/token was not accepted/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Enter a different token" }));
    await waitFor(() => expect(screen.getByLabelText("API token")).toBeInTheDocument());
  });

  it("formats null scores as unknown", () => {
    expect(formatScore(null)).toBe("unknown");
    expect(formatScore(0)).toBe("0.0");
  });
});
