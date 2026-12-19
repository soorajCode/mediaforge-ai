import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, formatScore, idempotencyKey, unwrap, type Schemas } from "../api/client";

type Target = Schemas["TopicTransition"]["to"];
const LABELS: Record<string, string> = {
  approved: "Approve", rejected: "Reject", archived: "Archive", candidate: "Return to candidates", duplicate: "Mark duplicate",
};

export function TopicPanel({ topicId, onClose }: { topicId: string; onClose: () => void }) {
  const qc = useQueryClient();
  const topic = useQuery({
    queryKey: ["topic", topicId],
    queryFn: async () => unwrap(await api.GET("/api/v1/topics/{topic_id}", { params: { path: { topic_id: topicId } } })),
  });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["topic", topicId] });
    qc.invalidateQueries({ queryKey: ["topics"] });
  };
  const transition = useMutation({
    mutationFn: async ({ to, version }: { to: Target; version: number }) =>
      unwrap(
        await api.POST("/api/v1/topics/{topic_id}/transitions", {
          params: { path: { topic_id: topicId }, header: { "Idempotency-Key": idempotencyKey() } },
          body: { to, expected_version: version },
        }),
      ),
    onSettled: refresh,
  });
  const [total, setTotal] = useState("");
  const [reason, setReason] = useState("");
  const override = useMutation({
    mutationFn: async (value: number | null) =>
      unwrap(
        await api.POST("/api/v1/topics/{topic_id}/score-override", {
          params: { path: { topic_id: topicId }, header: { "Idempotency-Key": idempotencyKey() } },
          body: { total: value, reason },
        }),
      ),
    onSuccess: () => {
      setTotal("");
      setReason("");
    },
    onSettled: refresh,
  });
  const submitOverride = (e: FormEvent) => {
    e.preventDefault();
    override.mutate(total.trim() === "" ? null : Number(total));
  };

  if (topic.isPending) return <aside className="panel">Loading…</aside>;
  if (topic.isError) return <aside className="panel" role="alert">{topic.error.message}</aside>;
  const t = topic.data;
  const s = t.score;
  return (
    <aside className="panel" aria-labelledby="topic-h">
      <div className="toolbar">
        <h2 id="topic-h">{t.title}</h2>
        <button className="link" onClick={onClose} aria-label="Close topic">Close</button>
      </div>
      {t.angle && <p>{t.angle}</p>}
      <p className="muted">Status {t.status} · origin {t.origin} · version {t.version}</p>
      {t.duplicate_of_id && <p className="notice">Duplicate of topic {t.duplicate_of_id}</p>}

      <div className="actions">
        {t.allowed_transitions.filter((a) => a !== "produced").map((to) => (
          <button key={to} disabled={transition.isPending}
            onClick={() => transition.mutate({ to: to as Target, version: t.version })}>
            {LABELS[to] ?? to}
          </button>
        ))}
      </div>
      {transition.isError && <p role="alert">{transition.error.message}</p>}

      {s && (
        <section aria-labelledby="score-h">
          <h3 id="score-h">Score {formatScore(s.effective_total)}</h3>
          <p className="muted">
            Formula total {s.total.toFixed(1)} · evidence coverage {Math.round(s.coverage * 100)}%
            {s.override_total != null && ` · overridden to ${s.override_total} because “${s.override_reason}”`}
          </p>
          <table>
            <thead>
              <tr><th scope="col">Component</th><th scope="col" className="num">Weight</th>
                <th scope="col" className="num">Value</th><th scope="col">Source</th></tr>
            </thead>
            <tbody>
              {Object.entries(s.weights).map(([k, w]) => (
                <tr key={k}>
                  <td>{k.replace(/_/g, " ")}</td>
                  <td className="num">{w.toFixed(2)}</td>
                  <td className={`num ${s.components[k] == null ? "unknown" : ""}`}>{formatScore(s.components[k])}</td>
                  <td>{s.component_sources[k] ?? "no evidence"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="explain">{s.explanation}</p>
        </section>
      )}

      <form onSubmit={submitOverride} className="card">
        <h3>Override score</h3>
        <label htmlFor="ov-total">New total (0–100, leave blank to clear)</label>
        <input id="ov-total" type="number" min={0} max={100} step="0.1" value={total} onChange={(e) => setTotal(e.target.value)} />
        <label htmlFor="ov-reason">Reason (required, at least 5 characters)</label>
        <textarea id="ov-reason" value={reason} onChange={(e) => setReason(e.target.value)} />
        <button type="submit" disabled={reason.trim().length < 5 || override.isPending}>Save override</button>
        {override.isError && <p role="alert">{override.error.message}</p>}
      </form>

      <section aria-labelledby="ev-h">
        <h3 id="ev-h">Evidence</h3>
        {t.evidence.length === 0 && <p className="muted">No evidence recorded.</p>}
        <ul className="evidence">
          {t.evidence.map((e) => (
            <li key={e.id}>
              <strong>{e.kind}</strong>{e.component && ` → ${e.component}`}: {e.value == null ? "unknown" : `${e.value}${e.unit ? ` ${e.unit}` : ""}`}
              {" "}<span className="muted">({e.quality}{e.window ? `, ${e.window}` : ""})</span>
              {e.note && <div className="muted">{e.note}</div>}
            </li>
          ))}
        </ul>
      </section>
    </aside>
  );
}
