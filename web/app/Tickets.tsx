"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { getTickets, type Ticket } from "./api";
import { relativeTime, ticketNumber } from "./format";

/** Latest tickets beside the call, so a ticket appears the moment the agent files it. */
export default function Tickets() {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [error, setError] = useState("");
  const [fresh, setFresh] = useState<Set<number>>(new Set());
  const seen = useRef<Set<number> | null>(null);

  useEffect(() => {
    let alive = true;
    async function load() {
      try {
        const next = await getTickets(6);
        if (!alive) return;
        const known = seen.current;
        const added = known ? next.filter((t) => !known.has(t.id)).map((t) => t.id) : [];
        seen.current = new Set([...(known ?? []), ...next.map((t) => t.id)]);
        setTickets(next.slice(0, 5));
        setError("");
        if (added.length) {
          setFresh((current) => new Set([...current, ...added]));
          setTimeout(() => {
            if (alive) setFresh((c) => new Set([...c].filter((id) => !added.includes(id))));
          }, 8000);
        }
      } catch (e) {
        if (alive) setError(e instanceof Error ? e.message : "Could not load tickets.");
      }
    }
    void load();
    const timer = setInterval(() => void load(), 3000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);

  return (
    <aside className="recent" aria-label="Recent tickets">
      <div className="recent-head">
        <h2>Latest tickets</h2>
        <Link href="/tickets">View all</Link>
      </div>
      {error && <p className="notice" role="alert">{error}</p>}
      {!error && tickets.length === 0 && (
        <p className="muted">No tickets yet. Ask the agent to log one.</p>
      )}
      <ul>
        {tickets.map((t) => (
          <li key={t.id} className={fresh.has(t.id) ? "fresh" : undefined}>
            <span className={`dot p-${t.priority}`} aria-hidden />
            <p className="recent-title" lang="en">{t.title}</p>
            <p className="muted small recent-meta">
              {ticketNumber(t.id)} · {t.priority} · {relativeTime(t.created_at)}
            </p>
          </li>
        ))}
      </ul>
    </aside>
  );
}
