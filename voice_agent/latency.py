"""Per-turn latency tracking. No LiveKit imports, so it is easy to test."""

import math
from collections.abc import Mapping
from pathlib import Path

from typing import Literal

from pydantic import BaseModel


class TurnLatency(BaseModel):
    """All values are in seconds. None means LiveKit did not report it."""

    turn: int
    transcription_delay: float | None = None
    end_of_turn_delay: float | None = None
    llm_ttft: float | None = None
    tts_ttfb: float | None = None
    e2e: float
    interrupted: bool = False
    # "derived": LiveKit gave no e2e_latency (replies spoken by code with
    # session.say), so it is the agent's first-audio time minus the user's stop time.
    source: Literal["reported", "derived"] = "reported"

    def line(self) -> str:
        def ms(value: float | None) -> str:
            return "n/a" if value is None else f"{value * 1000:.0f}ms"

        flag = " (interrupted)" if self.interrupted else ""
        flag += " (derived)" if self.source == "derived" else ""
        return (
            f"[turn {self.turn}] end-to-end {ms(self.e2e)} | "
            f"transcript {ms(self.transcription_delay)}, "
            f"end-of-turn {ms(self.end_of_turn_delay)}, "
            f"LLM first token {ms(self.llm_ttft)}, "
            f"TTS first audio {ms(self.tts_ttfb)}{flag}"
        )


# LiveKit has been seen reporting stop times after start times; drop those turns.
MAX_PLAUSIBLE = 30.0


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile: always returns a value that was really observed."""
    if not values:
        raise ValueError("percentile of an empty list")
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


class LatencyTracker:
    """Joins the user-side and agent-side metrics of each turn."""

    def __init__(self, log_path: Path | None = None) -> None:
        self.turns: list[TurnLatency] = []
        self._user: Mapping[str, float] = {}
        self._log_path = log_path

    def add(
        self, role: str, metrics: Mapping[str, float], interrupted: bool = False
    ) -> TurnLatency | None:
        if role == "user":
            self._user = dict(metrics)
            return None
        # The greeting has no user turn before it, so it has no e2e latency.
        if role != "assistant":
            return None
        e2e, source = metrics.get("e2e_latency"), "reported"
        if e2e is None:
            e2e, source = self._derived(metrics), "derived"
        if e2e is None:
            return None

        turn = TurnLatency(
            turn=len(self.turns) + 1,
            transcription_delay=self._user.get("transcription_delay"),
            end_of_turn_delay=self._user.get("end_of_turn_delay"),
            llm_ttft=metrics.get("llm_node_ttft"),
            tts_ttfb=metrics.get("tts_node_ttfb"),
            e2e=e2e,
            interrupted=interrupted,
            source=source,
        )
        self._user = {}
        self.turns.append(turn)
        if self._log_path:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with self._log_path.open("a", encoding="utf-8") as handle:
                handle.write(turn.model_dump_json() + "\n")
        return turn

    def _derived(self, metrics: Mapping[str, float]) -> float | None:
        """For replies spoken by code. Needs both timestamps; skips impossible values."""
        stopped = self._user.get("stopped_speaking_at")
        started = metrics.get("started_speaking_at")
        if stopped is None or started is None:
            return None
        value = started - stopped
        return value if 0 <= value <= MAX_PLAUSIBLE else None

    def summary(self) -> str:
        if not self.turns:
            return "No complete turns were measured."
        e2e = [t.e2e for t in self.turns]
        return (
            f"{len(e2e)} turns | end-to-end p50 {percentile(e2e, 50) * 1000:.0f}ms, "
            f"p95 {percentile(e2e, 95) * 1000:.0f}ms"
        )
