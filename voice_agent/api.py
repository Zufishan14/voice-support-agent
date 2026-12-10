"""HTTP API for the browser UI: a LiveKit join token and the ticket list.

The LiveKit secret stays here. There is no user login, so run it locally only.
Run: uv run uvicorn voice_agent.api:create_app --factory --port 8000
"""

import logging
import os
import uuid
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Protocol

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from livekit import api
from pydantic import BaseModel

from voice_agent.db import PostgresRepository
from voice_agent.tickets import Stats, Ticket

logger = logging.getLogger("voice_agent.api")
DEFAULT_DATABASE_URL = "postgresql://support:support@localhost:5433/support"
LIVEKIT_KEYS = ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")


class TicketLister(Protocol):
    async def list_tickets(self, limit: int) -> list[Ticket]: ...
    async def stats(self) -> Stats: ...
    async def close(self) -> None: ...


class JoinInfo(BaseModel):
    url: str
    token: str
    room: str


def join_info(env: Mapping[str, str]) -> JoinInfo:
    """A token for one new room, so each browser session gets its own agent."""
    missing = [key for key in LIVEKIT_KEYS if not env.get(key)]
    if missing:
        raise HTTPException(503, f"Missing in .env: {', '.join(missing)}")
    room = f"support-{uuid.uuid4().hex[:12]}"
    token = (
        api.AccessToken(env["LIVEKIT_API_KEY"], env["LIVEKIT_API_SECRET"])
        .with_identity(f"caller-{uuid.uuid4().hex[:8]}")
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .to_jwt()
    )
    return JoinInfo(url=env["LIVEKIT_URL"], token=token, room=room)


def create_app(
    repo: TicketLister | None = None, env: Mapping[str, str] | None = None
) -> FastAPI:
    if env is None:
        load_dotenv(Path(__file__).parent.parent / ".env")
        env = os.environ
    store = repo or PostgresRepository(env.get("DATABASE_URL") or DEFAULT_DATABASE_URL)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await store.close()

    app = FastAPI(title="Voice support API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_methods=["GET", "POST"],
    )

    @app.post("/api/token")
    def token() -> JoinInfo:
        return join_info(env)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        """Liveness plus one real query, so a probe fails when Postgres is gone."""
        try:
            await store.list_tickets(1)
        except Exception as exc:
            logger.exception("health check failed")
            raise HTTPException(503, "The ticket database is not reachable.") from exc
        return {"status": "ok"}

    @app.get("/api/tickets")
    async def tickets(limit: int = Query(20, ge=1, le=500)) -> list[Ticket]:
        try:
            return await store.list_tickets(limit)
        except Exception as exc:
            logger.exception("list_tickets failed")
            raise HTTPException(503, "The ticket database is not reachable.") from exc

    @app.get("/api/stats")
    async def stats() -> Stats:
        try:
            return await store.stats()
        except Exception as exc:
            logger.exception("stats failed")
            raise HTTPException(503, "The ticket database is not reachable.") from exc

    return app
