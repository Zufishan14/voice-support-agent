"""Ticket logic and tool input/output models. No LiveKit or database imports.

Every function returns a ToolResult whose message is safe to say aloud, so the
agent never has to improvise around a failure.
"""

import logging
import re
from datetime import date, datetime
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from voice_agent.confirmation import Said, approval_problem

logger = logging.getLogger("voice_agent.tickets")

Priority = Literal["low", "medium", "high"]
UNAVAILABLE = "I can't reach the ticket system right now. Please try again shortly."


class NewTicket(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=5, max_length=2000)
    priority: Priority = "medium"


class Ticket(NewTicket):
    id: int
    status: str
    created_at: datetime


class DayCount(BaseModel):
    day: date
    count: int


class Stats(BaseModel):
    """Numbers for the dashboard. Days are UTC dates, oldest first."""

    total: int
    by_status: dict[str, int]
    by_priority: dict[str, int]
    per_day: list[DayCount]
    calls: int
    user_turns: int
    handoffs: int


class TicketLookup(BaseModel):
    ticket_id: int = Field(ge=1, le=2_147_483_647)

    @field_validator("ticket_id", mode="before")
    @classmethod
    def digits_only(cls, value: object) -> object:
        """Accept spoken forms such as 'TKT-1001' or '1 0 0 1'."""
        if isinstance(value, str):
            digits = re.sub(r"\D", "", value)
            return digits or value
        return value


class HandoffRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    reason: str = Field(min_length=3, max_length=500)


class ToolResult(BaseModel):
    ok: bool
    message: str
    ticket: Ticket | None = None
    # Set only when the number was valid and no such ticket exists, so the
    # caller can tell "no ticket 9999" apart from "the database is down".
    missing_id: int | None = None


class TicketRepository(Protocol):
    async def create_ticket(self, ticket: NewTicket) -> Ticket: ...
    async def get_ticket(self, ticket_id: int) -> Ticket | None: ...
    async def add_handoff(self, session_id: str, reason: str) -> None: ...


def _problem(exc: ValidationError) -> str:
    fields = ", ".join(sorted({str(e["loc"][0]) for e in exc.errors()}))
    return f"I need a clearer {fields}. Please ask the user for it."


_UNITS = "zero one two three four five six seven eight nine".split()
_TEENS = (
    "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def spoken_ticket_number(text: str) -> str | None:
    """A four-digit number as the user said it, e.g. 'one zero one six'.

    Used instead of the model's argument, which has been seen to drop digits.
    Returns None when unsure ('one thousand sixteen', Hindi number words).
    """
    runs = [""]
    tens_open = False
    for word in re.findall(r"[a-z]+|[0-9]+", text.casefold()):
        if word.isdigit():
            runs[-1] += word
        elif word in _UNITS:
            digit = str(_UNITS.index(word))
            # 'twenty one' is 21, not 201.
            runs[-1] = runs[-1][:-1] + digit if tens_open and digit != "0" else runs[-1] + digit
        elif word in _TEENS:
            runs[-1] += str(10 + _TEENS.index(word))
        elif word in _TENS:
            runs[-1] += f"{_TENS.index(word) + 2}0"
        else:
            runs.append("")
        tens_open = word in _TENS
    return next((run for run in runs if len(run) == 4), None)


class TicketService:
    """One instance per conversation, because it holds the pending draft."""

    def __init__(self, repo: TicketRepository, session_id: str) -> None:
        self._repo = repo
        self._session_id = session_id
        self._draft: NewTicket | None = None
        self._draft_at = 0
        self._question: str | None = None

    @property
    def pending(self) -> NewTicket | None:
        return self._draft

    def asked(self, question: str) -> None:
        """Record the exact confirmation question, so approval can require all of it."""
        self._question = question

    def draft(self, history: list[Said], title: str, description: str, priority: str) -> ToolResult:
        try:
            draft = NewTicket(title=title, description=description, priority=priority)
        except ValidationError as exc:
            return ToolResult(ok=False, message=_problem(exc))
        self._draft, self._draft_at = draft, len(history)
        self._question = None
        return ToolResult(
            ok=True,
            message=(
                f"Draft saved, NOT created. Read back the title '{draft.title}' and "
                f"{draft.priority} priority, then ask the user to confirm."
            ),
        )

    async def confirm(self, history: list[Said]) -> ToolResult:
        if self._draft is None:
            return ToolResult(
                ok=False, message="Ticket NOT created: there is no draft. Draft it first."
            )
        # Enforced in code, using what was actually said since the draft.
        problem = approval_problem(
            history[self._draft_at :], self._draft.title, self._draft.priority, self._question
        )
        if problem:
            return ToolResult(ok=False, message=f"Ticket NOT created. {problem}")
        draft, self._draft = self._draft, None
        try:
            ticket = await self._repo.create_ticket(draft)
        except Exception:
            logger.exception("create_ticket failed")
            self._draft = draft
            return ToolResult(ok=False, message=UNAVAILABLE)
        return ToolResult(ok=True, message=f"Created ticket number {ticket.id}.", ticket=ticket)

    async def status(self, ticket_id: str) -> ToolResult:
        try:
            lookup = TicketLookup(ticket_id=ticket_id)
        except ValidationError:
            return ToolResult(ok=False, message="That isn't a ticket number. Please ask for it again.")
        try:
            ticket = await self._repo.get_ticket(lookup.ticket_id)
        except Exception:
            logger.exception("get_ticket failed")
            return ToolResult(ok=False, message=UNAVAILABLE)
        if ticket is None:
            return ToolResult(
                ok=False,
                message=f"I found no ticket number {lookup.ticket_id}.",
                missing_id=lookup.ticket_id,
            )
        return ToolResult(
            ok=True,
            message=(
                f"Ticket {ticket.id}, '{ticket.title}', is {ticket.status} "
                f"with {ticket.priority} priority."
            ),
            ticket=ticket,
        )

    async def handoff(self, reason: str) -> ToolResult:
        try:
            request = HandoffRequest(reason=reason)
            await self._repo.add_handoff(self._session_id, request.reason)
        except ValidationError as exc:
            return ToolResult(ok=False, message=_problem(exc))
        except Exception:
            logger.exception("add_handoff failed")
            return ToolResult(ok=False, message="I couldn't record the handoff. Please try again shortly.")
        return ToolResult(
            ok=True,
            message=(
                "Request logged. Nobody is being connected now. Tell the user their "
                "request for a human is logged, and do not ask them to hold."
            ),
        )
