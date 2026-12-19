import { useState, type FormEvent } from "react";
import { tokenStore } from "../api/client";

export function TokenGate({ onSaved }: { onSaved: (t: string) => void }) {
  const [value, setValue] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const t = value.trim();
    if (!t) return;
    tokenStore.set(t);
    onSaved(t);
  };
  return (
    <main className="center">
      <form onSubmit={submit} className="card narrow">
        <h1>MediaForge Studio</h1>
        <label htmlFor="token">API token</label>
        <input id="token" type="password" autoComplete="off" value={value} onChange={(e) => setValue(e.target.value)} />
        <p className="muted">
          Run <code>mediaforge token</code> to print a new token. It is kept only for this browser tab.
        </p>
        <button type="submit" disabled={!value.trim()}>Continue</button>
      </form>
    </main>
  );
}
