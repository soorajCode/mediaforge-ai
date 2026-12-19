import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, formatScore, idempotencyKey, unwrap, type Schemas } from "../api/client";
import { TopicPanel } from "./TopicPanel";

type Status = Schemas["Topic"]["status"];
const STATUSES: (Status | "all")[] = ["all", "candidate", "approved", "rejected", "duplicate", "archived"];

export function BacklogPage({ brandId }: { brandId: string }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState<Status | "all">("candidate");
  const [selected, setSelected] = useState<string | null>(null);
  const topics = useQuery({
    queryKey: ["topics", brandId, status],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/brands/{brand_id}/topics", {
          params: {
            path: { brand_id: brandId },
            query: status === "all" ? { include_duplicates: true } : { status, include_duplicates: status === "duplicate" },
          },
        }),
      ),
  });
  const propose = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/v1/brands/{brand_id}/angle-jobs", {
          params: { path: { brand_id: brandId }, header: { "Idempotency-Key": idempotencyKey() } },
          body: { count: 5 },
        }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });

  return (
    <div className="split">
      <section aria-labelledby="backlog-h">
        <div className="toolbar">
          <h2 id="backlog-h">Topic backlog</h2>
          <label>
            Status{" "}
            <select value={status} onChange={(e) => setStatus(e.target.value as Status | "all")}>
              {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </label>
          <button onClick={() => propose.mutate()} disabled={propose.isPending}>
            {propose.isPending ? "Queuing…" : "Propose 5 angles"}
          </button>
        </div>
        {propose.isSuccess && (
          <p className="notice" role="status">
            Angle job queued ({propose.data.status}). New candidates appear here when the worker finishes; see Jobs.
          </p>
        )}
        {propose.isError && <p role="alert">Could not queue the job: {propose.error.message}</p>}
        {topics.isPending && <p>Loading topics…</p>}
        {topics.isError && <p role="alert">{topics.error.message}</p>}
        {topics.isSuccess && topics.data.items.length === 0 && <p className="muted">No topics with status “{status}”.</p>}
        {topics.isSuccess && topics.data.items.length > 0 && (
          <table>
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">Title</th>
                <th scope="col">Pillar</th>
                <th scope="col" className="num">Score</th>
                <th scope="col" className="num" title="Share of score weight backed by known evidence">Evidence coverage</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {topics.data.items.map((t, i) => (
                <tr key={t.id} aria-selected={selected === t.id} onClick={() => setSelected(t.id)}>
                  <td>{i + 1}</td>
                  <td>
                    <button className="link" onClick={() => setSelected(t.id)}>{t.title}</button>
                    {t.score?.override_total != null && <span className="badge">overridden</span>}
                  </td>
                  <td>{t.pillar ?? "—"}</td>
                  <td className="num">{formatScore(t.score?.effective_total)}</td>
                  <td className="num">{t.score ? `${Math.round(t.score.coverage * 100)}%` : "unknown"}</td>
                  <td><span className={`status s-${t.status}`}>{t.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      {selected && <TopicPanel topicId={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}
