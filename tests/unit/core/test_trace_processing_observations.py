"""The observation scope's select and render functions (#392)."""

from __future__ import annotations

from datetime import UTC, datetime

import structlog

from metis.core.trace_processing import (
    Problem,
    render_observation_detailed,
    select_by_observation,
    turns,
)
from metis.core.traces import Observation, Trace


def _t(second: int) -> datetime:
    return datetime(2026, 1, 1, 0, 0, second, tzinfo=UTC)


def _trace(trace_id: str, *extra: Observation) -> Trace:
    root = Observation(
        id=f"{trace_id}-root",
        trace_id=trace_id,
        type="SPAN",
        name="turn",
        input="q",
        output="a",
        start_time=_t(0),
    )
    return Trace(id=trace_id, session_id="s", observations=(root, *extra))


def _tool(trace_id: str, id: str, second: int, **fields: object) -> Observation:
    values: dict[str, object] = {
        "type": "TOOL",
        "name": "search",
        "input": {"q": "x"},
        "output": "found",
        "parent_observation_id": f"{trace_id}-root",
        "start_time": _t(second),
    }
    values.update(fields)
    return Observation(id=id, trace_id=trace_id, **values)  # type: ignore[arg-type]


def _two_turns() -> tuple[Trace, Trace]:
    first = _trace(
        "t1",
        # Listed out of time order, to check that the select sorts by start time.
        _tool("t1", "late", 5),
        _tool("t1", "early", 2, type="GENERATION", name="plan"),
    )
    second = _trace("t2", _tool("t2", "other", 1))
    return first, second


def test_select_by_observation_gives_each_observation_in_time_order() -> None:
    selected = select_by_observation(turns(_two_turns()))
    assert not isinstance(selected, Problem)
    assert list(selected) == [
        "turn:1/observation:t1-root",
        "turn:1/observation:early",
        "turn:1/observation:late",
        "turn:2/observation:t2-root",
        "turn:2/observation:other",
    ]
    turn, observation = selected["turn:2/observation:other"]
    assert (turn.index, observation.id) == (1, "other")


def test_a_session_with_no_observation_to_judge_is_a_problem() -> None:
    only_score = Trace(
        id="t1",
        session_id="s",
        observations=(Observation(id="e", trace_id="t1", type="EVALUATOR"),),
    )
    assert select_by_observation(turns((only_score,))) == Problem(
        kind="no_match", detail="The session has no observation to judge."
    )
    assert select_by_observation(()) == Problem(
        kind="no_match", detail="The session has no turns."
    )


def test_render_observation_shows_its_turn_input_and_output() -> None:
    agent = Observation(
        id="agent",
        trace_id="t1",
        type="AGENT",
        name="researcher",
        parent_observation_id="t1-root",
        start_time=_t(1),
    )
    tool = _tool("t1", "tool", 2, parent_observation_id="agent")
    selected = select_by_observation(turns((_trace("t1", agent, tool),)))
    assert not isinstance(selected, Problem)
    assert render_observation_detailed(selected["turn:1/observation:tool"]) == (
        '## Turn 1: TOOL search (researcher)\nInput: {"q": "x"}\nOutput: found'
    )


def test_render_observation_marks_empty_payloads_media_and_errors() -> None:
    tool = _tool(
        "t1",
        "tool",
        2,
        name=None,
        input=None,
        output="@@@langfuseMedia:type=image/png|id=m1|source=bytes@@@",
        level="ERROR",
        status_message="timed out",
    )
    selected = select_by_observation(turns((_trace("t1", tool),)))
    assert not isinstance(selected, Problem)
    assert render_observation_detailed(selected["turn:1/observation:tool"]) == (
        "## Turn 1: TOOL (no name)\n"
        "Input: [not recorded]\n"
        "Output: [unreadable: unsupported: holds a Langfuse media reference "
        "(image/png, id m1) that METIS does not fetch]\n"
        "[error: timed out]"
    )


def test_an_evaluator_observation_is_never_selected() -> None:
    # An EVALUATOR observation is a score Langfuse recorded about the target, not the target's work.
    trace = _trace("t1", _tool("t1", "score", 1, type="EVALUATOR", name="judge"))
    selected = select_by_observation(turns((trace,)))
    assert not isinstance(selected, Problem)
    assert list(selected) == ["turn:1/observation:t1-root"]


def test_two_observations_sharing_an_id_log_a_warning() -> None:
    trace = _trace("t1", _tool("t1", "same", 1), _tool("t1", "same", 2))
    with structlog.testing.capture_logs() as logs:
        select_by_observation(turns((trace,)))
    assert any(
        entry["log_level"] == "warning" and "same" in entry["event"] for entry in logs
    )


def test_render_observation_shows_a_model_calls_menu_before_its_input() -> None:
    tools = [
        {"type": "function", "function": {"name": "search", "description": "Finds."}},
        {"type": "function", "function": {"name": "answer"}},
    ]
    call = _tool(
        "t1",
        "call",
        2,
        type="GENERATION",
        name="plan",
        input={"messages": [{"role": "user", "content": "q"}], "tools": tools},
        output="a",
    )
    selected = select_by_observation(turns((_trace("t1", call),)))
    assert not isinstance(selected, Problem)
    rendered = render_observation_detailed(selected["turn:1/observation:call"])
    assert rendered.startswith(
        "## Turn 1: GENERATION plan\n"
        "Tools offered: search, answer\n"
        "- search: Finds.\n"
        "Input: "
    )


def test_render_observation_says_when_a_model_call_records_no_menu() -> None:
    call = _tool("t1", "call", 2, type="GENERATION", name="plan", input="q")
    selected = select_by_observation(turns((_trace("t1", call),)))
    assert not isinstance(selected, Problem)
    assert render_observation_detailed(selected["turn:1/observation:call"]) == (
        "## Turn 1: GENERATION plan\nTools offered: not recorded\nInput: q\nOutput: found"
    )
