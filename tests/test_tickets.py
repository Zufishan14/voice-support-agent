import asyncio
from datetime import UTC, datetime

from voice_agent.confirmation import Said, is_yes
from voice_agent.tickets import UNAVAILABLE, NewTicket, Ticket, TicketService


class FakeRepo:
    def __init__(self, broken: bool = False) -> None:
        self.tickets: dict[int, Ticket] = {}
        self.handoffs: list[tuple[str, str]] = []
        self.broken = broken

    def _check(self) -> None:
        if self.broken:
            raise ConnectionError("database down")

    async def create_ticket(self, ticket: NewTicket) -> Ticket:
        self._check()
        new_id = 1001 + len(self.tickets)
        saved = Ticket(
            **ticket.model_dump(), id=new_id, status="open", created_at=datetime.now(UTC)
        )
        self.tickets[new_id] = saved
        return saved

    async def get_ticket(self, ticket_id: int) -> Ticket | None:
        self._check()
        return self.tickets.get(ticket_id)

    async def add_handoff(self, session_id: str, reason: str) -> None:
        self._check()
        self.handoffs.append((session_id, reason))


def user(text: str) -> Said:
    return Said(role="user", text=text)


def agent(text: str) -> Said:
    return Said(role="assistant", text=text)


ASKED = [user("VPN is broken")]
APPROVED = ASKED + [
    agent("Title: VPN is down, high priority. Create it?"),
    user("Yes, create it."),
]


def draft(service: TicketService) -> None:
    assert service.draft(ASKED, "VPN is down", "VPN fails to connect", "high").ok


def test_creates_once_after_readback_and_yes() -> None:
    repo = FakeRepo()
    service = TicketService(repo, "s")
    draft(service)
    assert not asyncio.run(service.confirm(ASKED)).ok
    result = asyncio.run(service.confirm(APPROVED))
    assert result.ok and result.ticket is not None and result.ticket.id == 1001
    assert not asyncio.run(service.confirm(APPROVED)).ok  # no duplicate
    assert len(repo.tickets) == 1


def test_replay_split_sentence_does_not_create() -> None:
    """Seen in voice testing: a pause split the request and a ticket was made."""
    repo = FakeRepo()
    service = TicketService(repo, "s")
    before = [user("My mouse")]
    assert service.draft(before, "Mouse issue", "Mouse not working", "medium").ok
    after = before + [
        agent("The draft has"),
        user("is not working. Can you please create a ticket?"),
    ]
    assert not asyncio.run(service.confirm(after)).ok
    assert repo.tickets == {}


def test_yes_without_hearing_the_draft_does_not_create() -> None:
    service = TicketService(FakeRepo(), "s")
    draft(service)
    result = asyncio.run(service.confirm(ASKED + [agent("The draft has"), user("yes")]))
    assert not result.ok and "NOT created" in result.message


def test_is_yes_is_strict() -> None:
    for text in ("yes", "Yes, please create the ticket.", "OK, go ahead", "हाँ जी"):
        assert is_yes(text), text
    for text in ("no", "yes but make it low", "can you please create a ticket?",
                 "no, make it high priority", "", "create a ticket"):
        assert not is_yes(text), text


def test_invalid_draft_is_explained() -> None:
    result = TicketService(FakeRepo(), "s").draft([], "x", "VPN fails", "urgent")
    assert not result.ok
    assert "priority, title" in result.message


def test_status_accepts_spoken_forms() -> None:
    service = TicketService(FakeRepo(), "s")
    draft(service)
    asyncio.run(service.confirm(APPROVED))
    for spoken in ("1001", "TKT-1001", "1 0 0 1"):
        assert "is open" in asyncio.run(service.status(spoken)).message


def test_unknown_and_nonsense_ids() -> None:
    service = TicketService(FakeRepo(), "s")
    missing = asyncio.run(service.status("9999"))
    assert "no ticket number 9999" in missing.message
    # The caller needs "no such ticket" apart from "the database is down".
    assert missing.missing_id == 9999
    for bad in ("abc", "0", "99999999999999"):
        result = asyncio.run(service.status(bad))
        assert "isn't a ticket number" in result.message
        assert result.missing_id is None


def test_a_broken_database_is_not_reported_as_a_missing_ticket() -> None:
    service = TicketService(FakeRepo(broken=True), "s")
    assert asyncio.run(service.status("1001")).missing_id is None


def test_database_down_is_speakable_and_draft_survives() -> None:
    repo = FakeRepo(broken=True)
    service = TicketService(repo, "s")
    draft(service)
    assert asyncio.run(service.confirm(APPROVED)).message == UNAVAILABLE
    assert asyncio.run(service.status("1001")).message == UNAVAILABLE
    assert not asyncio.run(service.handoff("wants a person")).ok
    repo.broken = False
    assert asyncio.run(service.confirm(APPROVED)).ok


def test_handoff_records_reason() -> None:
    repo = FakeRepo()
    assert asyncio.run(TicketService(repo, "s1").handoff("  wants a person ")).ok
    assert repo.handoffs == [("s1", "wants a person")]


def test_confirm_without_draft() -> None:
    assert not asyncio.run(TicketService(FakeRepo(), "s").confirm(APPROVED)).ok
