import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, formatMoney, idempotencyKey, unwrap } from "../api/client";

function currentPeriod(): string {
  // Budget periods are calendar months in Asia/Kolkata (ADR-0007).
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit" })
    .formatToParts(new Date());
  return `${parts.find((p) => p.type === "year")!.value}-${parts.find((p) => p.type === "month")!.value}`;
}

export function BudgetPage({ brandId }: { brandId: string }) {
  const qc = useQueryClient();
  const period = currentPeriod();
  const usage = useQuery({
    queryKey: ["usage", period],
    queryFn: async () => unwrap(await api.GET("/api/v1/usage", { params: { query: { period } } })),
  });
  const budgets = useQuery({
    queryKey: ["budgets", period],
    queryFn: async () => unwrap(await api.GET("/api/v1/budgets", { params: { query: { period } } })),
  });
  const kill = useMutation({
    mutationFn: async (enabled: boolean) =>
      unwrap(await api.POST("/api/v1/kill-switches", {
        params: { header: { "Idempotency-Key": idempotencyKey() } },
        body: { scope_type: "global", enabled, reason: enabled ? "Stopped from Studio" : "Resumed from Studio" },
      })),
    onSettled: () => qc.invalidateQueries({ queryKey: ["usage"] }),
  });

  return (
    <section aria-labelledby="budget-h">
      <h2 id="budget-h">Budget for {period}</h2>
      {usage.isPending && <p>Loading…</p>}
      {usage.isError && <p role="alert">{usage.error.message}</p>}
      {usage.isSuccess && (
        <>
          <dl className="stats">
            <div><dt>Monthly cap</dt><dd>{formatMoney(usage.data.cap)}</dd></div>
            <div><dt>Spent</dt><dd>{formatMoney(usage.data.settled)}</dd></div>
            <div><dt>Reserved for running jobs</dt><dd>{formatMoney(usage.data.held)}</dd></div>
            <div><dt>Remaining</dt><dd>{formatMoney(usage.data.remaining)}</dd></div>
          </dl>
          {usage.data.simulated_settled.amount_minor > 0 && (
            <p className="notice">
              {formatMoney(usage.data.simulated_settled)} of the spend is simulated by mock providers. It still counts
              against the cap so budget behaviour can be tested, but no money was charged.
            </p>
          )}
          <div className="card">
            <h3>Kill switch</h3>
            <p>
              {usage.data.kill_switch
                ? "On. No new paid step can start until you turn it off."
                : "Off. Paid steps run within the cap."}
            </p>
            <button className={usage.data.kill_switch ? "" : "danger"} disabled={kill.isPending}
              onClick={() => kill.mutate(!usage.data.kill_switch)}>
              {usage.data.kill_switch ? "Turn kill switch off" : "Stop all paid work"}
            </button>
            {kill.isError && <p role="alert">{kill.error.message}</p>}
          </div>
          {usage.data.by_capability.length > 0 && (
            <table>
              <thead><tr><th scope="col">Capability</th><th scope="col">Provider</th><th scope="col" className="num">Cost</th></tr></thead>
              <tbody>
                {usage.data.by_capability.map((l) => (
                  <tr key={`${l.capability}-${l.provider}`}><td>{l.capability}</td><td>{l.provider}</td>
                    <td className="num">{formatMoney(l.cost)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
      {budgets.isSuccess && (
        <>
          <h3>Caps</h3>
          <ul>
            {budgets.data.map((b) => (
              <li key={b.id}>
                {b.scope_type === "global" ? "All brands" : b.scope_id === brandId ? "This brand" : `Brand ${b.scope_id}`}:{" "}
                {formatMoney(b.used)} of {formatMoney(b.cap)}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
