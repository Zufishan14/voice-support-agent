"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getStats, getTickets, type Priority, type Stats, type Ticket } from "./api";
import { DayColumns, PriorityBar } from "./charts";
import { absoluteTime, relativeTime, ticketNumber } from "./format";

type SortKey = "id" | "title" | "priority" | "created_at";
const RANK: Record<Priority, number> = { low: 0, medium: 1, high: 2 };
const FILTERS: ("all" | Priority)[] = ["all", "high", "medium", "low"];
const POLL_MS = 5000;

function Stat({ label, value, note }: { label: string; value: number; note?: string }) {
  return (
    <div className="stat">
      <p className="stat-label">{label}</p>
      <p className="stat-value">{value.toLocaleString("en")}</p>
      {note && <p className="muted small">{note}</p>}
    </div>
  );
}

function Drawer({ ticket, onClose }: { ticket: Ticket; onClose: () => void }) {
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    close.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="scrim" onClick={onClose}>
      <aside
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-label={`Ticket ${ticket.id}`}
        onClick={(e) => e.stopPropagation()}
      >
        <button ref={close} className="drawer-close" onClick={onClose} aria-label="Close">×</button>
        <p className="muted">{ticketNumber(ticket.id)}</p>
        <h2>{ticket.title}</h2>
        <dl>
          <dt>Priority</dt>
          <dd><span className={`dot p-${ticket.priority}`} aria-hidden /> {ticket.priority}</dd>
          <dt>Status</dt>
          <dd>{ticket.status}</dd>
          <dt>Created</dt>
          <dd>{absoluteTime(ticket.created_at)}</dd>
        </dl>
        <h3>What the caller said</h3>
        <p className="body">{ticket.description}</p>
      </aside>
    </div>
  );
}

export default function Dashboard() {
  const [tickets, setTickets] = useState<Ticket[] | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"all" | Priority>("all");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "id", dir: -1 });
  const [open, setOpen] = useState<Ticket | null>(null);
  const [fresh, setFresh] = useState<Set<number>>(new Set());
  const seen = useRef<Set<number> | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, numbers] = await Promise.all([
        getTickets(500),
        getStats().catch((e: unknown) => {
          setError(
            e instanceof Error && e.message === "Not Found"
              ? "The API is out of date. Restart the uvicorn process, then reload."
              : e instanceof Error
                ? e.message
                : "Could not load stats.",
          );
          return null;
        }),
      ]);
      const known = seen.current;
      const added = known ? list.filter((t) => !known.has(t.id)).map((t) => t.id) : [];
      seen.current = new Set(list.map((t) => t.id));
      setTickets(list);
      if (numbers) {
        setStats(numbers);
        setError("");
      }
      if (added.length) {
        setFresh(new Set(added));
        setTimeout(() => setFresh(new Set()), 8000);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load tickets.");
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(timer);
  }, [load]);

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const filtered = (tickets ?? []).filter(
      (t) =>
        (filter === "all" || t.priority === filter) &&
        (!needle ||
          `${t.id} ${t.title} ${t.description}`.toLowerCase().includes(needle)),
    );
    const { key, dir } = sort;
    return filtered.sort((a, b) => {
      const result =
        key === "priority"
          ? RANK[a.priority] - RANK[b.priority]
          : key === "title"
            ? a.title.localeCompare(b.title)
            : key === "created_at"
              ? a.created_at.localeCompare(b.created_at)
              : a.id - b.id;
      return (result || a.id - b.id) * dir;
    });
  }, [tickets, query, filter, sort]);

  const week = stats ? stats.per_day.slice(-7).reduce((sum, d) => sum + d.count, 0) : 0;
  const header = (key: SortKey, label: string) => (
    <th aria-sort={sort.key === key ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
      <button onClick={() => setSort((s) => ({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : key === "title" ? 1 : -1 }))}>
        {label}
        <span aria-hidden className="arrow">{sort.key === key ? (sort.dir === 1 ? "↑" : "↓") : ""}</span>
      </button>
    </th>
  );

  return (
    <>
      <div className="page-head">
        <h1>Tickets</h1>
        <p className="muted">Every ticket the voice agent has logged. Updates every few seconds.</p>
      </div>

      {error && (
        <p className="notice" role="alert">
          {error} <button className="link" onClick={() => void load()}>Try again</button>
        </p>
      )}

      {stats && (
        <>
          <div className="board">
            <section className="card hero">
              <p className="stat-label">All tickets</p>
              <p className="hero-value">{stats.total.toLocaleString("en")}</p>
              <p className="muted">{week} in the last 7 days</p>
              <div className="stats">
                <Stat label="Open" value={stats.by_status.open ?? 0} />
                <Stat label="High priority" value={stats.by_priority.high ?? 0} />
                <Stat label="Calls" value={stats.calls} />
                <Stat label="Handoffs" value={stats.handoffs} />
              </div>
            </section>
            <section className="card">
              <h2>Created per day</h2>
              <p className="muted small">Last 14 days, UTC</p>
              <DayColumns data={stats.per_day} />
            </section>
          </div>
          <div className="board two">
            <section className="card">
              <h2>By priority</h2>
              <PriorityBar counts={stats.by_priority} />
            </section>
            <section className="card">
              <h2>Voice calls</h2>
              <div className="stats">
                <Stat label="Calls recorded" value={stats.calls} />
                <Stat label="Things callers said" value={stats.user_turns} />
                <Stat label="Handoffs requested" value={stats.handoffs} />
              </div>
            </section>
          </div>
        </>
      )}

      <section className="card table-card">
        <div className="toolbar">
          <input
            type="search"
            placeholder="Search by number, title or description"
            aria-label="Search tickets"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <div className="chips" role="group" aria-label="Priority">
            {FILTERS.map((f) => (
              <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>
                {f === "all" ? "All" : f[0].toUpperCase() + f.slice(1)}
              </button>
            ))}
          </div>
          <p className="muted small count" aria-live="polite">
            {tickets ? `${rows.length} of ${tickets.length}` : ""}
          </p>
        </div>

        {tickets && tickets.length === 0 && (
          <p className="empty">No tickets yet. Start a call on the Talk page and ask the agent to log one.</p>
        )}
        {tickets && tickets.length > 0 && rows.length === 0 && (
          <p className="empty">Nothing matches. Clear the search or choose All.</p>
        )}
        {rows.length > 0 && (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {header("id", "Ticket")}
                  {header("title", "Title")}
                  {header("priority", "Priority")}
                  <th>Status</th>
                  {header("created_at", "Created")}
                </tr>
              </thead>
              <tbody>
                {rows.map((t) => (
                  <tr
                    key={t.id}
                    className={fresh.has(t.id) ? "fresh" : undefined}
                    onClick={() => setOpen(t)}
                  >
                    <td className="num">{ticketNumber(t.id)}</td>
                    <td>
                      <button className="row-open" onClick={() => setOpen(t)}>{t.title}</button>
                    </td>
                    <td><span className={`dot p-${t.priority}`} aria-hidden /> {t.priority}</td>
                    <td>{t.status}</td>
                    <td title={absoluteTime(t.created_at)}>{relativeTime(t.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {!tickets && !error && <p className="empty">Loading…</p>}
      </section>

      {open && <Drawer ticket={open} onClose={() => setOpen(null)} />}
    </>
  );
}
