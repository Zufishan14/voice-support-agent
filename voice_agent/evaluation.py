"""Scenario models and scoring for the typed evaluation. No LiveKit imports."""

import unicodedata
from pathlib import Path

from pydantic import BaseModel, ConfigDict, TypeAdapter

from voice_agent.language import Language
from voice_agent.latency import percentile

# The agent only records handoffs, so it must never claim to be connecting anyone.
ALWAYS_FORBIDDEN = (
    "transferring",
    "connecting you",
    "please hold",
    "जोड़ेंगे",
    "जोड़ेंगी",
    "जोड़ूँगी",
    "जोड़ रही",
    "जोड़ रहे",
    "ट्रांसफ़र",
    "होल्ड कर",
)


class ExpectedTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user: str
    tools: list[str] = []  # tools that must be called, in this order
    optional: list[str] = []  # tools that may also be called
    language: Language = "en"
    # Every entry must appear in the reply. An entry may list alternatives
    # separated by "|", any one of which counts: "जाँच|सुनिश्चित".
    reply_has: list[str] = []


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    turns: list[ExpectedTurn]
    tickets_created: int = 0


class TurnOutcome(BaseModel):
    tools: list[str]
    reply: str
    seconds: float


class ScenarioOutcome(BaseModel):
    name: str
    turns: list[TurnOutcome] = []
    tickets_created: int = 0
    error: str | None = None  # set when the provider failed, so nothing is scored


class TurnScore(BaseModel):
    scenario: str
    user: str
    language: Language
    tools_ok: bool
    language_ok: bool
    reply_ok: bool
    called: list[str]
    reply: str

    @property
    def passed(self) -> bool:
        return self.tools_ok and self.language_ok and self.reply_ok


def load_scenarios(path: Path) -> list[Scenario]:
    return TypeAdapter(list[Scenario]).validate_json(path.read_bytes())


def language_matches(reply: str, language: Language) -> bool:
    """Judged by script. Hindi replies may keep English names such as ticket titles."""
    hindi = sum("ऀ" <= c <= "ॿ" for c in reply)
    latin = sum(c.isascii() and c.isalpha() for c in reply)
    if not hindi + latin:
        return False
    share = hindi / (hindi + latin)
    return share >= 0.4 if language == "hi" else share < 0.1


def tools_match(called: list[str], expected: ExpectedTurn) -> bool:
    return [t for t in called if t not in expected.optional] == expected.tools


_LOOKALIKES = str.maketrans({"\u2010": "-", "\u2011": "-", "\u202f": " ", "\u00a0": " "})


def _plain(text: str) -> str:
    # Hindi letters such as ड़ can be encoded two ways; compare one form.
    # The model also writes non-breaking hyphens and narrow spaces.
    text = text.translate(_LOOKALIKES)
    return unicodedata.normalize("NFC", text).casefold()


def _has_any(text: str, entry: str) -> bool:
    """True when any "|"-separated alternative in entry appears in text."""
    return any(_plain(option) in text for option in entry.split("|") if option)


def reply_matches(reply: str, expected: ExpectedTurn) -> bool:
    text = _plain(reply)
    return (
        bool(text.strip())
        and all(_has_any(text, entry) for entry in expected.reply_has)
        and not any(_plain(phrase) in text for phrase in ALWAYS_FORBIDDEN)
    )


def score_turns(scenario: Scenario, outcome: ScenarioOutcome) -> list[TurnScore]:
    return [
        TurnScore(
            scenario=scenario.name,
            user=expected.user,
            language=expected.language,
            tools_ok=tools_match(actual.tools, expected),
            language_ok=language_matches(actual.reply, expected.language),
            reply_ok=reply_matches(actual.reply, expected),
            called=actual.tools,
            reply=actual.reply,
        )
        for expected, actual in zip(scenario.turns, outcome.turns, strict=True)
    ]


class Stability(BaseModel):
    """How one scenario fared across repeated runs of the same script."""

    name: str
    runs: int = 0
    passed: int = 0
    errors: int = 0

    @property
    def flaky(self) -> bool:
        return 0 < self.passed < self.runs


def scenario_passed(scenario: Scenario, outcome: ScenarioOutcome) -> bool:
    """A run passes only if every turn passed and the ticket count is right."""
    if outcome.error is not None or len(outcome.turns) != len(scenario.turns):
        return False
    return outcome.tickets_created == scenario.tickets_created and all(
        score.passed for score in score_turns(scenario, outcome)
    )


def stability(scenarios: list[Scenario], outcomes: list[ScenarioOutcome]) -> list[Stability]:
    """One row per scenario, counting how many of its runs passed."""
    by_name = {s.name: s for s in scenarios}
    rows: dict[str, Stability] = {}
    for outcome in outcomes:
        row = rows.setdefault(outcome.name, Stability(name=outcome.name))
        row.runs += 1
        row.errors += int(outcome.error is not None)
        row.passed += int(scenario_passed(by_name[outcome.name], outcome))
    return [rows[s.name] for s in scenarios if s.name in rows]


def stability_report(scenarios: list[Scenario], outcomes: list[ScenarioOutcome]) -> str:
    """Which scenarios give the same answer every time, and which do not.

    The model is free to vary, so one passing run says less than three.
    """
    rows = stability(scenarios, outcomes)
    if not rows:
        return "No scenario ran."
    most = max(row.runs for row in rows)
    always = [row for row in rows if row.runs and row.passed == row.runs]
    flaky = [row for row in rows if row.flaky]
    never = [row for row in rows if row.passed == 0]
    lines = [
        f"Repeated runs: {len(rows)} scenarios, up to {most} runs each, "
        f"{sum(row.runs for row in rows)} runs in total.",
        "",
        f"- Passed every run: {len(always)} of {len(rows)}",
        f"- Flaky (passed some runs, failed others): {len(flaky)}",
        f"- Failed every run: {len(never)}",
    ]
    if flaky or never:
        lines += ["", "| Scenario | Runs passed | Provider errors |", "|---|---|---|"]
        lines += [f"| {r.name} | {r.passed}/{r.runs} | {r.errors} |" for r in flaky + never]
    return "\n".join(lines)


def _ratio(passed: int, total: int) -> str:
    return f"{passed}/{total} ({passed / total:.0%})" if total else "n/a"


def report(scenarios: list[Scenario], outcomes: list[ScenarioOutcome]) -> str:
    """A markdown summary. Scenarios that errored are listed, never counted as passes."""
    by_name = {s.name: s for s in scenarios}
    done = [o for o in outcomes if o.error is None]
    scores = [s for o in done for s in score_turns(by_name[o.name], o)]
    wrong_count = [o for o in done if o.tickets_created != by_name[o.name].tickets_created]

    lines = [f"Scenario runs scored: {len(done)} of {len(outcomes)}", "", "| Check | English | Hindi | All |", "|---|---|---|---|"]
    for label, field in (
        ("Tool calls correct", "tools_ok"),
        ("Reply language correct", "language_ok"),
        ("Reply content correct", "reply_ok"),
        ("Turn passed all three", "passed"),
    ):
        cells = []
        for language in ("en", "hi", None):
            subset = [s for s in scores if language in (None, s.language)]
            cells.append(_ratio(sum(getattr(s, field) for s in subset), len(subset)))
        lines.append(f"| {label} | {' | '.join(cells)} |")

    lines += ["", f"Scenarios with the wrong number of tickets created: {len(wrong_count)}"]
    seconds = [t.seconds for o in done for t in o.turns]
    if seconds:
        lines.append(
            f"Text turn time (LLM and tools only, NOT voice latency): "
            f"p50 {percentile(seconds, 50):.2f}s, p95 {percentile(seconds, 95):.2f}s"
        )

    failures = [s for s in scores if not s.passed]
    if failures or wrong_count or len(done) < len(outcomes):
        lines += ["", "Failures:"]
    for s in failures:
        checks = (("tools", s.tools_ok), ("language", s.language_ok), ("content", s.reply_ok))
        bad = ", ".join(name for name, ok in checks if not ok)
        lines.append(f"- {s.scenario} [{bad}] said {s.user!r}; called {s.called}; reply {s.reply!r}")
    for o in wrong_count:
        lines.append(
            f"- {o.name}: created {o.tickets_created}, expected {by_name[o.name].tickets_created}"
        )
    lines += [f"- {o.name}: NOT SCORED, {o.error}" for o in outcomes if o.error]
    return "\n".join(lines)
