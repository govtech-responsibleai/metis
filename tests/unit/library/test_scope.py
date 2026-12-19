"""The scope definitions in metis.library.scope (#392)."""

from __future__ import annotations

from datetime import UTC, datetime

from metis.core.trace_processing import Problem
from metis.core.traces import GradingInput, Observation, Trace
from metis.library.grader import GraderArgs
from metis.library.scope import SCOPE_DEFINITIONS
from metis.library.taxonomy import Scope


def _input() -> GradingInput:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    observations = (
        Observation(id="root", trace_id="t", type="SPAN", input="q", output="a"),
        Observation(
            id="call",
            trace_id="t",
            type="GENERATION",
            name="plan",
            parent_observation_id="root",
            start_time=start,
        ),
        Observation(
            id="tool",
            trace_id="t",
            type="TOOL",
            name="search",
            parent_observation_id="root",
            start_time=start,
        ),
    )
    trace = Trace(id="t", session_id="s", observations=observations)
    return GradingInput(session_id="s", traces=(trace,))


def test_the_observation_scope_selects_every_observation() -> None:
    selected = SCOPE_DEFINITIONS[Scope.OBSERVATION].select(_input(), GraderArgs())
    assert not isinstance(selected, Problem)
    assert list(selected) == [
        "turn:1/observation:call",
        "turn:1/observation:tool",
        "turn:1/observation:root",
    ]


def test_the_observation_scope_tells_the_judge_it_sees_one_observation() -> None:
    instructions = SCOPE_DEFINITIONS[Scope.OBSERVATION].instructions(
        "turn:2/observation:g"
    )
    assert "the one observation from Turn 2 inside <scope_item>" in instructions
    assert "step" not in instructions
