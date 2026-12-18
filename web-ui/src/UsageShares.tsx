import { useEffect, useState } from "react";
import type { Session, Snapshot } from "./types";

export function Pills({ x }: { x: Session }) {
  return <>{x.pills?.map(p => <small className="usage-pill" key={p}>{p}</small>)}</>;
}

export function UsageShares({ snapshot, jump, reveal }: { reveal: () => void; snapshot: Snapshot; jump: (x: Session) => void }) {
  const [fallback, setFallback] = useState("");
  const local = snapshot.usage.local;
  useEffect(() => {
    if (!fallback || !snapshot.view.has_arc) return;
    const x = snapshot.sessions.find(s => s.sid === fallback);
    if (x && !x.active) {
      setFallback("");
      jump(x);
    }
  }, [fallback, snapshot, jump]);
  if (!local) return null;
  return <details className="usage-shares">
    <summary>By chat · observed tokens</summary>
    <p>{local.coverage} Skipped sources: {local.skipped}</p>
    {!local.windows.length && <p>Window tokens unavailable</p>}
    {local.windows.map(w => <section key={w.label + w.resets_at}>
      <strong>{w.label} · {w.total.toLocaleString()} tokens · resets {new Date(w.resets_at * 1000).toLocaleString()}</strong>
      {w.chats.map(c => <div key={c.session_id}>
        <button type="button" onClick={() => {
          const x = snapshot.sessions.find(s => s.sid === c.session_id);
          if (x && (!x.active || snapshot.view.show_live)) {
            setFallback("");
            jump(x);
          } else {
            setFallback(c.session_id);
            if (!x && !snapshot.view.has_arc) reveal();
          }
        }}>
          <b>{c.name}</b> <small>{c.session_id}</small>
          <span>{c.pill}</span>
        </button>
        {fallback === c.session_id && <article role="status">Outside loaded chats · {c.name} · {c.session_id} · {c.pill}</article>}
        <small>{c.detail}</small>
      </div>)}
    </section>)}
  </details>;
}
