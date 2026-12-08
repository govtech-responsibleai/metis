"""Tests for the trace check of the check-eval-ready-observability skill.

The baseline is real toyapp sessions saved by `metis engine evaluate`, in
`tests/fixtures/traces/toyapp/`. They pass every
requirement except T9, which the toyapp fails until govtech-responsibleai/agentic-eval-toyapp#104
is fixed. Each other test breaks one row of a saved session, the way a silent break would.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from metis.core.trace_processing import turns
from metis.core.traces import Observation, SessionTraces, Trace

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / ".agents/skills/check-eval-ready-observability/check_traces.py"
SAVED = REPO / "tests/fixtures/traces/toyapp"
SESSIONS = (
    "44db0e4b-0582-4dd8-b5b3-90221914aafc",
    "949090b5-5cbe-4d7d-a8e8-9263d163a5a3",
)
TRACE_REQUIREMENTS = ("T4", "T5", "T6", "T8", "T10", "T11", "T12", "T13", "T22")


def _load_script() -> Any:
    spec = importlib.util.spec_from_file_location("check_traces", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Dataclasses look their module up while the class is made, so register it first.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ct = _load_script()


def _saved() -> list[dict[str, Any]]:
    return [
        json.loads((SAVED / f"{sid}.json").read_text(encoding="utf-8"))
        for sid in SESSIONS
    ]


def _results(
    saved: list[dict[str, Any]], tool_names: frozenset[str] = frozenset()
) -> dict[str, Any]:
    all_turns = [
        turn
        for data in saved
        for turn in turns(SessionTraces.model_validate(data).to_traces())
    ]
    return {item.id: item for item in ct.check_traces(all_turns, tool_names)}


def _rows(saved: list[dict[str, Any]], type_: str) -> list[dict[str, Any]]:
    return [
        row
        for data in saved
        for trace in data["traces"]
        for row in trace["observations"]
        if row.get("type") == type_
    ]


def test_toyapp_fails_only_t9() -> None:
    results = _results(_saved())

    assert {i: results[i].result for i in TRACE_REQUIREMENTS} == dict.fromkeys(
        TRACE_REQUIREMENTS, "pass"
    )
    assert results["T9"].result == "fail"


def test_a_step_with_no_end_time_fails_t22() -> None:
    saved = _saved()
    span = _rows(saved, "SPAN")[0]
    del span["endTime"]

    result = _results(saved)["T22"]

    assert result.result == "fail"
    assert span["id"] in result.findings[0]


def test_an_event_with_no_end_time_passes_t22() -> None:
    # An event records one moment, so Langfuse can store it with no end time.
    saved = _saved()
    span = _rows(saved, "SPAN")[0]
    span["type"] = "EVENT"
    del span["endTime"]

    assert _results(saved)["T22"].result == "pass"


def test_usage_on_only_some_generations_fails_t10() -> None:
    saved = _saved()
    del _rows(saved, "GENERATION")[0]["usageDetails"]

    result = _results(saved)["T10"]

    assert result.result == "fail"
    assert "usage_of() sums past" in result.findings[0]


def test_a_usage_key_with_no_price_fails_t12() -> None:
    saved = _saved()
    del _rows(saved, "GENERATION")[0]["costDetails"]["output"]

    result = _results(saved)["T12"]

    assert result.result == "fail"
    assert "no price for ['output']" in result.findings[0]


def test_a_generation_with_no_cost_fails_t12() -> None:
    saved = _saved()
    generation = _rows(saved, "GENERATION")[0]
    generation["totalCost"] = None
    generation["costDetails"] = {}

    assert _results(saved)["T12"].result == "fail"


def test_a_sent_total_cost_is_cant_tell_for_t12() -> None:
    saved = _saved()
    for generation in _rows(saved, "GENERATION"):
        generation["costDetails"] = {"total": generation["totalCost"]}

    assert _results(saved)["T12"].result == "can't tell"


def test_a_generation_with_no_model_fails_t11() -> None:
    saved = _saved()
    _rows(saved, "GENERATION")[0]["model"] = None

    assert _results(saved)["T11"].result == "fail"


def test_a_model_call_recorded_as_a_span_fails_t8() -> None:
    saved = _saved()
    _rows(saved, "GENERATION")[0]["type"] = "SPAN"

    assert _results(saved)["T8"].result == "fail"


def test_a_tool_call_recorded_as_a_span_fails_t13() -> None:
    saved = _saved()
    for tool in _rows(saved, "TOOL"):
        tool["type"] = "SPAN"

    results = _results(saved, frozenset({"search_knowledge_base"}))

    assert results["T13"].result == "fail"


def test_no_tool_observation_is_cant_tell_for_t13() -> None:
    # The toyapp's model asks for a tool in a JSON format of its own, so without the tool
    # names from the code check, nothing in the trace names the span as a tool call.
    saved = _saved()
    for tool in _rows(saved, "TOOL"):
        tool["type"] = "SPAN"

    assert _results(saved)["T13"].result == "can't tell"


def test_an_observation_whose_parent_is_gone_fails_t4() -> None:
    saved = _saved()
    _rows(saved, "TOOL")[0]["parentObservationId"] = "filtered-out"

    assert _results(saved)["T4"].result == "fail"


def test_a_root_input_without_a_role_fails_t5() -> None:
    saved = _saved()
    root = next(r for r in _rows(saved, "AGENT") if r.get("isRootObservation"))
    root["input"] = json.dumps({"message": "hello"})

    assert _results(saved)["T5"].result == "fail"


# ---------------------------------------------------------------------------
# T1 to T3, from the test conversations
# ---------------------------------------------------------------------------

TOKEN = "chk-4f9a"


def _sent(
    way: str = "runner", a_id: str | None = "s-a", b_id: str | None = "s-b"
) -> Any:
    return ct.Sent(
        token=TOKEN,
        started_at="2026-12-07T00:00:00+00:00",
        way=way,
        conversations={
            "A": ct.Conversation(
                messages=[f"{TOKEN} A{i}: question {i}" for i in (1, 2, 3)],
                runner_session_id=a_id,
            ),
            "B": ct.Conversation(
                messages=[f"{TOKEN} B1: question"], runner_session_id=b_id
            ),
        },
    )


def _trace(trace_id: str, session_id: str | None, text: str, minute: int) -> Trace:
    root = Observation.model_validate(
        {
            "id": f"o-{trace_id}",
            "traceId": trace_id,
            "sessionId": session_id,
            "isRootObservation": True,
            "type": "AGENT",
            "name": "turn",
            "input": text,
            "output": "answer",
            "startTime": f"2026-12-07T00:{minute:02d}:00Z",
        }
    )
    return Trace.from_observations(trace_id, session_id or "", [root])


def _conversations(
    a_session: str = "s-a", b_session: str = "s-b", extra: bool = False
) -> tuple[dict[str, list[Observation]], dict[str, tuple[Trace, ...]]]:
    a = [
        _trace(f"a{i}", a_session, f"{TOKEN} A{i}: question {i}", i) for i in (1, 2, 3)
    ]
    b = [_trace("b1", b_session, f"{TOKEN} B1: question", 9)]
    if extra:
        a.append(_trace("job", a_session, "nightly summary", 5))
    found = {
        "A1": [a[0].root],
        "A2": [a[1].root],
        "A3": [a[2].root],
        "B1": [b[0].root],
    }
    sessions: dict[str, list[Trace]] = {}
    for trace in [*a, *b]:
        sessions.setdefault(trace.root.session_id or "", []).append(trace)
    ordered = {
        sid: tuple(sorted(ts, key=lambda t: t.root.start_time))
        for sid, ts in sessions.items()
    }
    return found, ordered


def _sent_results(sent: Any, found: Any, sessions: Any) -> dict[str, str]:
    return {item.id: item.result for item in ct.check_sent(sent, found, sessions)}


def test_good_conversations_pass_t1_to_t3() -> None:
    assert _sent_results(_sent(), *_conversations()) == {
        "T1": "pass",
        "T2": "pass",
        "T3": "pass",
    }


def test_one_session_for_both_conversations_fails_t2() -> None:
    results = _sent_results(_sent(b_id="s-a"), *_conversations(b_session="s-a"))

    assert results["T2"] == "fail"


def test_a_returned_id_that_differs_from_the_traces_fails_t2() -> None:
    assert _sent_results(_sent(a_id="other"), *_conversations())["T2"] == "fail"


def test_messages_sent_by_hand_leave_the_returned_id_unchecked() -> None:
    assert _sent_results(_sent(way="hand"), *_conversations())["T2"] == "can't tell"


def test_an_extra_trace_in_the_session_fails_t3() -> None:
    assert _sent_results(_sent(), *_conversations(extra=True))["T3"] == "fail"


def test_a_message_not_found_is_cant_tell_not_a_failure() -> None:
    found, sessions = _conversations()
    found = copy.copy(found)
    found["A2"] = []

    results = _sent_results(_sent(), found, sessions)

    assert results["T1"] == "can't tell"


def test_no_message_found_leaves_t1_to_t3_undecided() -> None:
    # The traces went to a Langfuse project that the keys cannot read, so
    # nothing is found. T2 must not pass just because nothing contradicts it.
    found = {label: [] for label in ("A1", "A2", "A3", "B1")}

    results = _sent_results(_sent(), found, {})

    assert results == {"T1": "can't tell", "T2": "can't tell", "T3": "can't tell"}


def test_a_given_session_leaves_t2_and_t3_undecided() -> None:
    _, sessions = _conversations()

    results = _sent_results(None, {}, sessions)

    assert results == {"T1": "pass", "T2": "can't tell", "T3": "can't tell"}


@pytest.mark.parametrize("label", ["A1", "B1"])
def test_a_marked_root_with_no_session_id_fails_t1(label: str) -> None:
    found, sessions = _conversations()
    root = found[label][0]
    found[label] = [root.model_copy(update={"session_id": None})]

    assert _sent_results(_sent(), found, sessions)["T1"] == "fail"


def test_the_runner_action_quotes_the_message_word_for_word() -> None:
    from metis.engine.simulation.runners.spans import Spans

    message = f"{TOKEN} A1: How many days of leave can I carry over?"

    assert Spans.of(ct.runner_action(message)).texts == [message]


@pytest.mark.parametrize(
    ("sent_nothing", "notice", "is_problem"),
    [
        (True, None, True),
        # The runner may have retried after the problem it notes, so a notice
        # alone does not mean the message failed.
        (False, "Your message got an error response (status 422).", False),
        (False, None, False),
    ],
)
def test_a_turn_the_runner_did_not_send_is_a_send_error(
    sent_nothing: bool, notice: str | None, is_problem: bool
) -> None:
    observation = SimpleNamespace(sent_nothing=sent_nothing, notice=notice)

    assert (ct.send_problem(observation) is not None) == is_problem


NOTHING_FOUND = {label: [] for label in ("A1", "A2", "A3", "B1")}


def test_no_trace_in_the_project_points_at_the_apps_keys() -> None:
    reason = ct.missing_reason(
        NOTHING_FOUND, rows_seen=0, started_at="2026-12-07T14:02Z"
    )

    assert reason is not None
    assert "LANGFUSE_PUBLIC_KEY" in reason


def test_traces_without_the_messages_point_at_the_root_input() -> None:
    reason = ct.missing_reason(
        NOTHING_FOUND, rows_seen=12, started_at="2026-12-07T14:02Z"
    )

    assert reason is not None
    assert "T5" in reason


def test_a_found_message_needs_no_reason() -> None:
    found, _ = _conversations()

    assert ct.missing_reason(found, rows_seen=4, started_at="2026-12-07T14:02Z") is None


METIS_KEYS = {"LANGFUSE_PUBLIC_KEY": "pk-1", "LANGFUSE_BASE_URL": "https://lf.example"}


@pytest.mark.parametrize(
    ("app_env", "status"),
    [
        (METIS_KEYS, "ok"),
        ({**METIS_KEYS, "LANGFUSE_PUBLIC_KEY": "pk-2"}, "failed"),
        ({**METIS_KEYS, "LANGFUSE_BASE_URL": "https://lf.example/"}, "ok"),
        ({}, "can't tell"),
    ],
)
def test_the_apps_langfuse_keys_are_compared_with_metiss(
    app_env: dict[str, str], status: str
) -> None:
    check = ct.compare_app_keys(app_env, METIS_KEYS)

    assert check.status == status
    assert "pk-" not in check.detail


def test_only_specifications_with_a_binding_count(tmp_path: Path) -> None:
    bound = tmp_path / "evaluations/specifications/toyapp"
    unbound = tmp_path / "evaluations/specifications/draft"
    for folder, extra in ((bound, "target_binding: toyapp-api.yaml\n"), (unbound, "")):
        folder.mkdir(parents=True)
        (folder / "specification.yaml").write_text(f"id: x\n{extra}", encoding="utf-8")

    assert ct.find_specifications(tmp_path) == [bound / "specification.yaml"]
