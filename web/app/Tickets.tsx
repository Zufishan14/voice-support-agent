"use client";

import { useEffect, useRef, useState } from "react";
import { getTickets, type Ticket } from "./api";

// Polling keeps this simple; the list is small and local.
const REFRESH_MS = 3000;

const timeFormat = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});

export default function Tickets() {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [error, setError] = useState("");
  const [fresh, setFresh] = useState<ReadonlySet<number>>(new Set());
  // IDs present on the first load; anything else was created while the page was open.
  const initial = useRef<Set<number> | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const latest = await getTickets();
        if (active) {
          const before = (initial.current ??= new Set(latest.map((t) => t.id)));
          setFresh(new Set(latest.filter((t) => !before.has(t.id)).map((t) => t.id)));
          setTickets(latest);
          setError("");
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Could not load tickets.");
      }
    }
    void load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  return (
    <section className="panel">
      <h2>Tickets</h2>
      {error && <p role="alert">{error}</p>}
      {!error && tickets.length === 0 && <p>No tickets yet.</p>}
      <div className="tickets">
        <table>
          <thead>
            <tr>
              <th>No.</th>
              <th>Subject</th>
              <th>Priority</th>
              <th>Status</th>
              <th>Created</th>
            </tr>
          </thead>
          <tbody>
            {tickets.map((ticket) => (
              <tr key={ticket.id} className={fresh.has(ticket.id) ? "fresh" : undefined}>
                <td>{ticket.id}</td>
                <td>
                  {ticket.title}
                  {fresh.has(ticket.id) && <em>New</em>}
                </td>
                <td className={`priority ${ticket.priority}`}>{ticket.priority}</td>
                <td className="status">{ticket.status}</td>
                <td className="created">{timeFormat.format(new Date(ticket.created_at))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
