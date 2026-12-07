import json
from pathlib import Path

import pytest

from voice_agent.latency import LatencyTracker, percentile


def test_percentile_nearest_rank() -> None:
    values = [float(i) for i in range(1, 21)]
    assert percentile(values, 50) == 10.0
    assert percentile(values, 95) == 19.0
    assert percentile([3.0], 95) == 3.0


def test_percentile_empty_raises() -> None:
    with pytest.raises(ValueError):
        percentile([], 50)


def test_turn_joins_user_and_agent_metrics(tmp_path: Path) -> None:
    log = tmp_path / "logs" / "latency.jsonl"
    tracker = LatencyTracker(log)
    tracker.add("user", {"transcription_delay": 0.2, "end_of_turn_delay": 0.5})
    turn = tracker.add(
        "assistant", {"llm_node_ttft": 0.4, "tts_node_ttfb": 0.3, "e2e_latency": 1.25}
    )
    assert turn is not None
    assert turn.end_of_turn_delay == 0.5
    assert "end-to-end 1250ms" in turn.line()
    assert json.loads(log.read_text())["e2e"] == 1.25


def test_greeting_is_not_counted() -> None:
    tracker = LatencyTracker()
    assert tracker.add("assistant", {"tts_node_ttfb": 0.3}) is None
    assert tracker.summary() == "No complete turns were measured."


def test_user_metrics_are_not_reused() -> None:
    tracker = LatencyTracker()
    tracker.add("user", {"end_of_turn_delay": 0.5})
    tracker.add("assistant", {"e2e_latency": 1.0})
    second = tracker.add("assistant", {"e2e_latency": 2.0})
    assert second is not None and second.end_of_turn_delay is None


def test_reply_spoken_by_code_gets_a_derived_latency() -> None:
    tracker = LatencyTracker()
    tracker.add("user", {"stopped_speaking_at": 100.0, "end_of_turn_delay": 0.5})
    turn = tracker.add("assistant", {"started_speaking_at": 101.4})
    assert turn is not None
    assert turn.source == "derived"
    assert turn.e2e == pytest.approx(1.4)
    assert "(derived)" in turn.line()


def test_reported_latency_is_preferred_over_derived() -> None:
    tracker = LatencyTracker()
    tracker.add("user", {"stopped_speaking_at": 100.0})
    turn = tracker.add("assistant", {"e2e_latency": 2.0, "started_speaking_at": 101.0})
    assert turn is not None and turn.source == "reported" and turn.e2e == 2.0


@pytest.mark.parametrize("started", [99.0, 500.0])
def test_impossible_derived_values_are_skipped(started: float) -> None:
    tracker = LatencyTracker()
    tracker.add("user", {"stopped_speaking_at": 100.0})
    assert tracker.add("assistant", {"started_speaking_at": started}) is None
    assert tracker.turns == []


def test_derived_needs_a_user_turn() -> None:
    assert LatencyTracker().add("assistant", {"started_speaking_at": 5.0}) is None
