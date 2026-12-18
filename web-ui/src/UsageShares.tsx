import { useEffect, useState } from "react";
import type { Session, Snapshot } from "./types";

const format = (n: number) => n.toLocaleString("en-US");
const stamp = (n: number) => new Date(n * 1000).toLocaleString(undefined, {
  month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit"
});
const pct = (n: number) => n > 0 && n < .1 ? "<0.1%" : n.toFixed(1) + "%";

export function Pills({ x }: { x: Session }) {
  if (!x.windowShares?.length) return <>{x.pills?.map(p => <small className="usage-pill" key={p}>{p}</small>)}</>;
  return <div className="window-meters" aria-label="This chat’s share of observed tokens">
    {x.windowShares.map(m => <div className="window-meter" key={m.key} title={m.key + " · resets " + stamp(m.end)}>
      <span>{m.label} share{m.stale && " · stale"}</span>
      <progress aria-label={m.label + " share"} max={100} value={m.percent} />
      <b>{pct(m.percent)}</b><small>{format(m.tokens)} tokens</small>
    </div>)}
  </div>;
}

export function UsageShares({ snapshot, jump, reveal }: { reveal: () => void; snapshot: Snapshot; jump: (x: Session) => void }) {
  const [fallback, setFallback] = useState("");
  const [choice, choose] = useState("");
  const [expanded, expand] = useState(false);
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
  const key = (v: typeof local.windows[number]) => v.label + v.resets_at;
  const windows = [...local.windows].sort((a,b) => (b.last_seen ?? 0) - (a.last_seen ?? 0));
  const w = windows.find(v => key(v) === choice) ?? windows[0];
  const select = (id: string) => {
    const x = snapshot.sessions.find(s => s.sid === id);
    if (x && (!x.active || snapshot.view.show_live)) {
      setFallback("");
      jump(x);
      requestAnimationFrame(() => document.querySelector(`[data-sid="${CSS.escape(id)}"]`)?.scrollIntoView?.({block:"center"}));
    } else {
      setFallback(id);
      if (!x && !snapshot.view.has_arc) reveal();
    }
  };
  return <section className="usage-shares" aria-label="Observed usage by chat">
    <div className="share-head">
      <strong>By chat · observed tokens</strong>
      {w && <select aria-label="Usage window" value={key(w)} onChange={e => {choose(e.target.value); expand(false); setFallback("");}}>
        {windows.map(v => <option value={key(v)} key={key(v)}>{v.limit_id ?? v.label} · {v.slot} {v.period} · resets {stamp(v.resets_at)}</option>)}
      </select>}
      {w && <span>{format(w.total)} tokens · {w.chats.length} chats{w.stale && " · stale"}</span>}
    </div>
    {!w ? <p>Window tokens unavailable</p> : <div className="share-list">
      {w.chats.slice(0, expanded ? undefined : 4).map((c,i) => <div key={c.session_id}>
        <button type="button" aria-label={c.name + " " + c.session_id + " " + c.pill} title={c.session_id + " · " + c.detail} onClick={() => select(c.session_id)}>
          <small>{i+1}</small>
          <span className="share-name"><b>{c.name}</b><small>{c.models?.join(" · ") || c.surface || "Model unavailable"} · {c.session_id.slice(-8)}</small></span>
          <progress aria-label="Observed share" max={100} value={c.share_pct ?? 0}/>
          <span>{c.total_tokens == null ? "—" : format(c.total_tokens)}</span>
          <strong>{c.share_pct == null ? "—" : pct(c.share_pct)}</strong>
        </button>
        {fallback === c.session_id && <article role="status">Outside loaded chats · {c.name} · {c.session_id} · {c.pill}</article>}
      </div>)}
    </div>}
    <footer>{w && w.chats.length>4 && <button type="button" aria-expanded={expanded} onClick={() => expand(!expanded)}>{expanded ? "Show top 4" : "Show all "+w.chats.length+" chats"}</button>}
      <details><summary>Observed share · quota debit unavailable</summary><p>{local.coverage} Skipped sources: {local.skipped}</p></details>
    </footer>
  </section>;
}
