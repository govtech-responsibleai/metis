"""A two-turn session for the tests of the evidence around a scope item (#441)."""

from __future__ import annotations

from datetime import UTC, datetime

from metis.core.traces import GradingInput, Observation, Trace


def _t(second: int) -> datetime:
    return datetime(2026, 1, 1, 0, 0, second, tzinfo=UTC)


def two_turn_session() -> GradingInput:
    """Turn 1 has a model call with a system prompt, a menu, one tool choice that ran and
    one that did not. Turn 2 has a tool run, and a span that gives no lines."""
    first = (
        Observation(
            id="r1",
            trace_id="t1",
            type="SPAN",
            input="q1",
            output="a1",
            start_time=_t(0),
        ),
        Observation(
            id="g1",
            trace_id="t1",
            type="GENERATION",
            name="plan",
            parent_observation_id="r1",
            start_time=_t(1),
            input={
                "messages": [
                    {"role": "system", "content": "Be brief."},
                    {"role": "user", "content": "q1"},
                ],
                "tools": [{"name": "search", "description": "Searches."}],
            },
            output={
                "role": "assistant",
                "content": "Searching.",
                "tool_calls": [
                    {"id": "c1", "function": {"name": "search", "arguments": "{}"}},
                    {"id": "c2", "function": {"name": "lookup", "arguments": "{}"}},
                ],
            },
        ),
        Observation(
            id="s1",
            trace_id="t1",
            type="TOOL",
            name="search",
            parent_observation_id="r1",
            start_time=_t(2),
            input={"q": "x"},
            output="hit",
        ),
    )
    second = (
        Observation(
            id="r2",
            trace_id="t2",
            type="SPAN",
            input="q2",
            output="a2",
            start_time=_t(10),
        ),
        Observation(
            id="f2",
            trace_id="t2",
            type="TOOL",
            name="fetch",
            parent_observation_id="r2",
            start_time=_t(11),
            input={"u": 1},
            output="page",
        ),
        Observation(
            id="p2",
            trace_id="t2",
            type="SPAN",
            name="group",
            parent_observation_id="r2",
            start_time=_t(12),
        ),
    )
    return GradingInput(
        traces=(
            Trace(id="t1", session_id="s", observations=first),
            Trace(id="t2", session_id="s", observations=second),
        ),
    )
