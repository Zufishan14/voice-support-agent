from pathlib import Path

from voice_agent.evaluation import (
    ExpectedTurn,
    Scenario,
    ScenarioOutcome,
    TurnOutcome,
    language_matches,
    load_scenarios,
    reply_matches,
    reply_matches,
    report,
    scenario_passed,
    stability,
    stability_report,
    tools_match,
)
from voice_agent.language import HANDOFF

FILE = Path(__file__).parent.parent / "eval" / "scenarios.json"


def test_scenario_file_is_valid_and_covers_both_languages() -> None:
    scenarios = load_scenarios(FILE)
    assert 15 <= len(scenarios) <= 25
    assert len({s.name for s in scenarios}) == len(scenarios)
    assert {t.language for s in scenarios for t in s.turns} == {"en", "hi"}


def test_tools_must_match_in_order_ignoring_optional_ones() -> None:
    turn = ExpectedTurn(user="x", tools=["draft_ticket"], optional=["search_faq"])
    assert tools_match(["search_faq", "draft_ticket"], turn)
    assert not tools_match(["draft_ticket", "confirm_ticket"], turn)
    assert not tools_match([], turn)


def test_language_is_judged_by_script() -> None:
    assert language_matches("ड्राफ्ट तैयार है: Keyboard issue, priority medium। क्या मैं यह टिकट बना दूँ?", "hi")
    assert not language_matches("According to the Printers article, check the paper.", "hi")
    assert language_matches("Your ticket is created.", "en")
    assert not language_matches("आपका टिकट बन गया है।", "en")
    assert not language_matches("", "en")


def test_reply_needs_required_text_and_no_false_claim() -> None:
    turn = ExpectedTurn(user="x", reply_has=["VPN connection"])
    assert reply_matches("According to the VPN connection article, restart.", turn)
    assert not reply_matches("Restart it.", turn)
    assert not reply_matches("VPN connection: I am transferring you now.", turn)


def test_report_counts_failures_and_never_scores_errors() -> None:
    scenarios = [
        Scenario(name="a", turns=[ExpectedTurn(user="hi", tools=["search_faq"])]),
        Scenario(name="b", turns=[ExpectedTurn(user="yo")]),
    ]
    outcomes = [
        ScenarioOutcome(
            name="a",
            turns=[TurnOutcome(tools=[], reply="Sure.", seconds=1.0)],
            tickets_created=1,
        ),
        ScenarioOutcome(name="b", error="rate limited"),
    ]
    text = report(scenarios, outcomes)
    assert "Scenario runs scored: 1 of 2" in text
    assert "| Tool calls correct | 0/1 (0%) | n/a | 0/1 (0%) |" in text
    assert "wrong number of tickets created: 1" in text
    assert "b: NOT SCORED, rate limited" in text


def test_hindi_false_promise_from_the_first_run_is_caught() -> None:
    turn = ExpectedTurn(user="x", language="hi")
    promise = "आपकी अनुरोध को दर्ज कर लिया गया है। हम जल्द ही आपको एक इंसान से जोड़ेंगे।"
    assert not reply_matches(promise, turn)
    assert reply_matches(HANDOFF["hi"], turn)
    assert reply_matches(HANDOFF["en"], ExpectedTurn(user="x"))


def test_lookalike_hyphens_and_spaces_still_match() -> None:
    turn = ExpectedTurn(user="x", reply_has=["Office Wi-Fi", "ticket 9999"])
    assert reply_matches("Office Wi\u2011Fi, ticket\u202f9999", turn)


def _scenario(name: str) -> Scenario:
    return Scenario(name=name, turns=[ExpectedTurn(user="hi", tools=["search_faq"])])


def _good(name: str) -> ScenarioOutcome:
    return ScenarioOutcome(
        name=name, turns=[TurnOutcome(tools=["search_faq"], reply="Sure.", seconds=1.0)]
    )


def _bad(name: str) -> ScenarioOutcome:
    return ScenarioOutcome(
        name=name, turns=[TurnOutcome(tools=[], reply="Sure.", seconds=1.0)]
    )


def test_a_run_passes_only_when_every_turn_and_the_ticket_count_are_right() -> None:
    scenario = _scenario("a")
    assert scenario_passed(scenario, _good("a"))
    assert not scenario_passed(scenario, _bad("a"))
    assert not scenario_passed(scenario, ScenarioOutcome(name="a", error="rate limited"))
    # Right turns, but it created a ticket the script did not ask for.
    extra = _good("a")
    extra.tickets_created = 1
    assert not scenario_passed(scenario, extra)


def test_a_short_run_is_a_failure_not_a_crash() -> None:
    # A provider failure mid-scenario leaves fewer turns than the script has.
    scenario = Scenario(name="a", turns=[ExpectedTurn(user="hi"), ExpectedTurn(user="bye")])
    assert not scenario_passed(scenario, ScenarioOutcome(name="a"))


def test_stability_counts_each_scenario_across_runs() -> None:
    scenarios = [_scenario("steady"), _scenario("flaky"), _scenario("broken")]
    outcomes = [
        _good("steady"), _good("steady"),
        _good("flaky"), _bad("flaky"),
        ScenarioOutcome(name="broken", error="rate limited"), _bad("broken"),
    ]
    rows = {row.name: row for row in stability(scenarios, outcomes)}
    assert (rows["steady"].passed, rows["steady"].runs) == (2, 2)
    assert rows["flaky"].flaky and rows["flaky"].passed == 1
    assert rows["broken"].passed == 0 and rows["broken"].errors == 1
    assert not rows["steady"].flaky


def test_stability_report_names_only_the_unreliable_scenarios() -> None:
    scenarios = [_scenario("steady"), _scenario("flaky")]
    outcomes = [_good("steady"), _good("steady"), _good("flaky"), _bad("flaky")]
    text = stability_report(scenarios, outcomes)
    assert "Passed every run: 1 of 2" in text
    assert "Flaky (passed some runs, failed others): 1" in text
    assert "| flaky | 1/2 | 0 |" in text
    assert "| steady |" not in text


def test_reply_has_accepts_any_alternative() -> None:
    expected = ExpectedTurn(user="x", reply_has=["Printers", "जाँच|सुनिश्चित"])
    assert reply_matches("Printers: जाँचें कि कागज़ है।", expected)
    assert reply_matches("Printers: कागज़ है, यह सुनिश्चित करें।", expected)
    # Neither alternative: the reply states a fact instead of an instruction.
    assert not reply_matches("Printers: प्रिंटर में कागज़ है।", expected)
    # Every entry is still required.
    assert not reply_matches("जाँचें कि कागज़ है।", expected)
