"""Postgres implementation of the ticket repository."""

import asyncio

import asyncpg

from voice_agent.tickets import DayCount, NewTicket, Stats, Ticket

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id          INTEGER GENERATED ALWAYS AS IDENTITY (START WITH 1001) PRIMARY KEY,
    title       TEXT NOT NULL,
    description TEXT NOT NULL,
    priority    TEXT NOT NULL CHECK (priority IN ('low', 'medium', 'high')),
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS handoffs (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id TEXT NOT NULL,
    reason     TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS transcripts (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id TEXT NOT NULL,
    role       TEXT NOT NULL,
    content    TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


class PostgresRepository:
    """Connects on first use, so the agent still starts if Postgres is down."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None
        self._lock = asyncio.Lock()

    async def _get_pool(self) -> asyncpg.Pool:
        async with self._lock:
            if self._pool is None:
                pool = await asyncpg.create_pool(
                    self._dsn, min_size=1, max_size=3, timeout=3, command_timeout=5
                )
                await pool.execute(SCHEMA)
                self._pool = pool
        return self._pool

    async def create_ticket(self, ticket: NewTicket) -> Ticket:
        pool = await self._get_pool()
        row = await pool.fetchrow(
            "INSERT INTO tickets (title, description, priority) VALUES ($1, $2, $3) RETURNING *",
            ticket.title,
            ticket.description,
            ticket.priority,
        )
        return Ticket(**dict(row))

    async def get_ticket(self, ticket_id: int) -> Ticket | None:
        pool = await self._get_pool()
        row = await pool.fetchrow("SELECT * FROM tickets WHERE id = $1", ticket_id)
        return Ticket(**dict(row)) if row else None

    async def list_tickets(self, limit: int) -> list[Ticket]:
        pool = await self._get_pool()
        rows = await pool.fetch("SELECT * FROM tickets ORDER BY id DESC LIMIT $1", limit)
        return [Ticket(**dict(row)) for row in rows]

    async def stats(self, days: int = 14) -> Stats:
        pool = await self._get_pool()
        status = await pool.fetch("SELECT status, count(*) AS n FROM tickets GROUP BY status")
        priority = await pool.fetch("SELECT priority, count(*) AS n FROM tickets GROUP BY priority")
        per_day = await pool.fetch(
            """
            SELECT d::date AS day, count(t.id) AS n
            FROM generate_series(
                date_trunc('day', now() AT TIME ZONE 'UTC') - make_interval(days => $1 - 1),
                date_trunc('day', now() AT TIME ZONE 'UTC'),
                interval '1 day') AS d
            LEFT JOIN tickets t
              ON date_trunc('day', t.created_at AT TIME ZONE 'UTC') = d
            GROUP BY d ORDER BY d
            """,
            days,
        )
        calls = await pool.fetchrow(
            "SELECT count(DISTINCT session_id) AS calls, "
            "count(*) FILTER (WHERE role = 'user') AS turns FROM transcripts"
        )
        handoffs = await pool.fetchval("SELECT count(*) FROM handoffs")
        by_status = {r["status"]: r["n"] for r in status}
        return Stats(
            total=sum(by_status.values()),
            by_status=by_status,
            by_priority={r["priority"]: r["n"] for r in priority},
            per_day=[DayCount(day=r["day"], count=r["n"]) for r in per_day],
            calls=calls["calls"],
            user_turns=calls["turns"],
            handoffs=handoffs,
        )

    async def add_handoff(self, session_id: str, reason: str) -> None:
        pool = await self._get_pool()
        await pool.execute(
            "INSERT INTO handoffs (session_id, reason) VALUES ($1, $2)", session_id, reason
        )

    async def add_transcript(self, session_id: str, role: str, content: str) -> None:
        pool = await self._get_pool()
        await pool.execute(
            "INSERT INTO transcripts (session_id, role, content) VALUES ($1, $2, $3)",
            session_id,
            role,
            content,
        )

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
