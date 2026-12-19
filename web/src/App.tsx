import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError, tokenStore, unwrap } from "./api/client";
import { BacklogPage } from "./pages/Backlog";
import { BudgetPage } from "./pages/Budget";
import { JobsPage } from "./pages/Jobs";
import { TokenGate } from "./pages/TokenGate";

type Tab = "backlog" | "jobs" | "budget";

export function App() {
  const [token, setToken] = useState<string | null>(tokenStore.get());
  if (!token) return <TokenGate onSaved={setToken} />;
  return (
    <Shell
      onSignOut={() => {
        tokenStore.clear();
        setToken(null);
      }}
    />
  );
}

function Shell({ onSignOut }: { onSignOut: () => void }) {
  const [tab, setTab] = useState<Tab>("backlog");
  const health = useQuery({ queryKey: ["health"], queryFn: async () => unwrap(await api.GET("/api/v1/health")) });
  const brands = useQuery({
    queryKey: ["brands"],
    queryFn: async () => unwrap(await api.GET("/api/v1/brands")),
  });

  if (brands.error instanceof ApiError && brands.error.problem.status === 401) {
    return (
      <main className="center">
        <p role="alert">That token was not accepted. Create a new one with <code>mediaforge token</code>.</p>
        <button onClick={onSignOut}>Enter a different token</button>
      </main>
    );
  }

  const brand = brands.data?.items[0];
  return (
    <div className="shell">
      <header>
        <strong>MediaForge Studio</strong>
        {brand && <span className="muted">{brand.name}</span>}
        {health.data && (
          <span className={`badge ${health.data.mode === "mock" ? "warn" : ""}`}>
            {health.data.mode === "mock" ? "Mock mode: no real provider calls" : "Live mode"}
          </span>
        )}
        <nav aria-label="Sections">
          {(["backlog", "jobs", "budget"] as const).map((t) => (
            <button key={t} aria-current={tab === t ? "page" : undefined} onClick={() => setTab(t)}>
              {t === "backlog" ? "Backlog" : t === "jobs" ? "Jobs" : "Budget"}
            </button>
          ))}
        </nav>
        <button className="link" onClick={onSignOut}>Sign out</button>
      </header>
      <main>
        {brands.isPending && <p>Loading…</p>}
        {brands.isError && !(brands.error instanceof ApiError && brands.error.problem.status === 401) && (
          <p role="alert">Could not reach the API: {brands.error.message}. Is <code>make dev</code> running?</p>
        )}
        {brands.isSuccess && !brand && (
          <p>No brand yet. Run <code>mediaforge demo-inc1</code> or create one through the API.</p>
        )}
        {brand && tab === "backlog" && <BacklogPage brandId={brand.id} />}
        {brand && tab === "jobs" && <JobsPage />}
        {brand && tab === "budget" && <BudgetPage brandId={brand.id} />}
      </main>
    </div>
  );
}
