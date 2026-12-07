"""Needs `docker compose up -d db`. Skipped when Postgres is not reachable."""

import asyncio
import os

import pytest

pytest.importorskip("asyncpg")

from voice_agent.db import PostgresRepository  # noqa: E402
from voice_agent.tickets import NewTicket  # noqa: E402

DSN = os.getenv("DATABASE_URL", "postgresql://support:support@localhost:5433/support")


def test_round_trip() -> None:
    async def run() -> None:
        repo = PostgresRepository(DSN)
        try:
            created = await repo.create_ticket(
                NewTicket(title="Integration test", description="Created by pytest")
            )
        except OSError:
            pytest.skip("Postgres is not running")
        assert created.id >= 1001
        assert await repo.get_ticket(created.id) == created
        assert created in await repo.list_tickets(5)
        assert await repo.get_ticket(2_147_483_647) is None
        stats = await repo.stats(days=14)
        assert stats.total >= 1 and sum(stats.by_priority.values()) == stats.total
        assert len(stats.per_day) == 14 and stats.per_day[-1].count >= 1
        # Leave no test data behind.
        pool = await repo._get_pool()
        await pool.execute("DELETE FROM tickets WHERE id = $1", created.id)
        await repo.close()

    asyncio.run(run())
