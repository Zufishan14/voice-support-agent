"""The API with a fake ticket store: no Postgres or LiveKit server needed."""

from datetime import UTC, datetime

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
jwt = pytest.importorskip("jwt")

from fastapi.testclient import TestClient  # noqa: E402

from voice_agent.api import create_app  # noqa: E402
from voice_agent.tickets import DayCount, Stats, Ticket  # noqa: E402

SECRET = "a-test-secret-that-is-long-enough-for-hs256"
ENV = {"LIVEKIT_URL": "ws://x", "LIVEKIT_API_KEY": "key", "LIVEKIT_API_SECRET": SECRET}


class FakeStore:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def list_tickets(self, limit: int) -> list[Ticket]:
        if self.fail:
            raise OSError("database down")
        return [
            Ticket(
                id=1001,
                title="Mouse not working",
                description="Does not click",
                status="open",
                created_at=datetime(2026, 12, 4, tzinfo=UTC),
            )
        ]

    async def stats(self) -> Stats:
        if self.fail:
            raise OSError("database down")
        return Stats(
            total=1,
            by_status={"open": 1},
            by_priority={"medium": 1},
            per_day=[DayCount(day=datetime(2026, 12, 4, tzinfo=UTC).date(), count=1)],
            calls=2,
            user_turns=9,
            handoffs=0,
        )

    async def close(self) -> None:
        pass


def test_token_joins_only_its_own_room() -> None:
    client = TestClient(create_app(FakeStore(), ENV))
    first, second = client.post("/api/token").json(), client.post("/api/token").json()
    claims = jwt.decode(first["token"], SECRET, algorithms=["HS256"])
    assert claims["video"]["room"] == first["room"] != second["room"]
    assert claims["video"]["roomJoin"] is True
    assert SECRET not in str(first)


def test_missing_livekit_settings_are_explained() -> None:
    response = TestClient(create_app(FakeStore(), {})).post("/api/token")
    assert response.status_code == 503
    assert "LIVEKIT_API_KEY" in response.json()["detail"]


def test_tickets_and_database_down() -> None:
    assert TestClient(create_app(FakeStore(), ENV)).get("/api/tickets").json()[0]["id"] == 1001
    assert TestClient(create_app(FakeStore(fail=True), ENV)).get("/api/tickets").status_code == 503


def test_ticket_limit_is_validated() -> None:
    client = TestClient(create_app(FakeStore(), ENV))
    assert client.get("/api/tickets?limit=100").status_code == 200
    assert client.get("/api/tickets?limit=0").status_code == 422
    assert client.get("/api/tickets?limit=501").status_code == 422


def test_stats_and_database_down() -> None:
    body = TestClient(create_app(FakeStore(), ENV)).get("/api/stats").json()
    assert body["total"] == 1 and body["per_day"][0]["day"] == "2026-12-04"
    assert TestClient(create_app(FakeStore(fail=True), ENV)).get("/api/stats").status_code == 503


def test_health_fails_when_the_database_is_gone() -> None:
    assert TestClient(create_app(FakeStore(), ENV)).get("/api/health").json() == {"status": "ok"}
    assert TestClient(create_app(FakeStore(fail=True), ENV)).get("/api/health").status_code == 503
