import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, idempotencyKey, unwrap, type Job } from "../api/client";

const ACTIVE = new Set(["QUEUED", "RUNNING", "WAITING_BUDGET", "WAITING_PROVIDER", "CANCEL_REQUESTED"]);

export function JobsPage() {
  const qc = useQueryClient();
  const jobs = useQuery({
    queryKey: ["jobs"],
    queryFn: async () => unwrap(await api.GET("/api/v1/jobs", { params: { query: { limit: 50 } } })),
    // Poll only while something is still moving.
    refetchInterval: (q) => (q.state.data?.items.some((j) => ACTIVE.has(j.status)) ? 2000 : false),
  });
  const done = () => {
    qc.invalidateQueries({ queryKey: ["jobs"] });
    qc.invalidateQueries({ queryKey: ["topics"] });
  };
  const cancel = useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.POST("/api/v1/jobs/{job_id}/cancel", {
        params: { path: { job_id: id }, header: { "Idempotency-Key": idempotencyKey() } },
      })),
    onSettled: done,
  });
  const resume = useMutation({
    mutationFn: async ({ id, reason }: { id: string; reason: string }) =>
      unwrap(await api.POST("/api/v1/jobs/{job_id}/resume", {
        params: { path: { job_id: id }, header: { "Idempotency-Key": idempotencyKey() } },
        body: { reason },
      })),
    onSettled: done,
  });

  return (
    <section aria-labelledby="jobs-h">
      <h2 id="jobs-h">Jobs</h2>
      {jobs.isPending && <p>Loading…</p>}
      {jobs.isError && <p role="alert">{jobs.error.message}</p>}
      {(cancel.isError || resume.isError) && <p role="alert">{(cancel.error ?? resume.error)?.message}</p>}
      {jobs.isSuccess && jobs.data.items.length === 0 && <p className="muted">No jobs yet.</p>}
      {jobs.isSuccess && jobs.data.items.length > 0 && (
        <table>
          <thead>
            <tr><th scope="col">Kind</th><th scope="col">Status</th><th scope="col">Steps</th>
              <th scope="col">Created</th><th scope="col">Actions</th></tr>
          </thead>
          <tbody>
            {jobs.data.items.map((j) => (
              <JobRow key={j.id} job={j} onCancel={() => cancel.mutate(j.id)}
                onResume={(reason) => resume.mutate({ id: j.id, reason })} />
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function JobRow({ job, onCancel, onResume }: { job: Job; onCancel: () => void; onResume: (r: string) => void }) {
  const [reason, setReason] = useState("");
  const err = job.error as { code?: string; message?: string } | null;
  return (
    <tr>
      <td>{job.kind}{job.simulated && <span className="badge warn">simulated</span>}</td>
      <td>
        <span className={`status j-${job.status}`}>{job.status}</span>
        {err && <div className="muted">{err.code}: {err.message}</div>}
      </td>
      <td>{job.stages.map((s) => `${s.name} ${s.status}${s.attempts > 1 ? ` ×${s.attempts}` : ""}`).join(" · ")}</td>
      <td>{new Date(job.created_at).toLocaleString()}</td>
      <td>
        {job.allowed_actions.includes("cancel") && <button onClick={onCancel}>Cancel</button>}
        {job.allowed_actions.includes("resume") && (
          <span className="inline-form">
            <input aria-label="Resume reason" placeholder="Why is it safe to resume?" value={reason}
              onChange={(e) => setReason(e.target.value)} />
            <button disabled={reason.trim().length < 5} onClick={() => onResume(reason)}>Resume</button>
          </span>
        )}
      </td>
    </tr>
  );
}
