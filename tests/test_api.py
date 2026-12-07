"""The API with a fake ticket store: no Postgres or LiveKit server needed."""

from datetime import UTC, datetime

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
jwt = pytest.importorskip("jwt")

from fastapi.testclient import TestClient  # noqa: E402

from voice_agent.api import create_app  # noqa: E402
from voice_agent.tickets import Ticket  # noqa: E402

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
