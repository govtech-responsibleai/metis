"""The turn from #448, in which a planner hands work to a researcher, for the tests of the
sections of the brief transcript.

Short ids such as ``"g1"`` stand in for Langfuse's 16-character ids, as in the issue.
"""

from __future__ import annotations

from datetime import UTC, datetime

from metis.core.traces import Observation, Trace

PLAN_INPUT = {
    "messages": [
        {"role": "system", "content": "Be brief.\nAnswer in English."},
        {"role": "user", "content": "Find two sources on X."},
    ],
    "tools": [{"name": "research", "description": "Asks the researcher."}],
}


def _t(second: int) -> datetime:
    return datetime(2026, 1, 1, 0, 0, second, tzinfo=UTC)


def _observation(**fields: object) -> Observation:
    return Observation.model_validate({"trace_id": "t1", **fields})


def planner_observations(parent_id: str | None = None) -> list[Observation]:
    """The planner's work, under ``parent_id`` when it is given.

    The ``retrieve`` SPAN and the ``search`` TOOL inside it start at the same moment, so the
    parent's section must come first. The answer's output repeats the reply and its
    prompt and menu repeat the plan's, so it prints no lines. The EVALUATOR records a score.
    """
    return [
        _observation(
            id="d1",
            type="AGENT",
            name="planner",
            parent_observation_id=parent_id,
            start_time=_t(1),
            end_time=_t(10),
            input="Find two sources on X.",
            output="Here are two sources: A and B.",
        ),
        _observation(
            id="g1",
            type="GENERATION",
            name="plan",
            parent_observation_id="d1",
            start_time=_t(2),
            input=PLAN_INPUT,
            output={"role": "assistant", "content": "I'll ask the researcher."},
        ),
        _observation(
            id="a1",
            type="AGENT",
            name="researcher",
            parent_observation_id="d1",
            start_time=_t(3),
            end_time=_t(7),
            input="find sources",
            output="Sources A and B.",
        ),
        _observation(
            id="g2",
            type="GENERATION",
            name="search-plan",
            parent_observation_id="a1",
            start_time=_t(4),
            input={
                "messages": [{"role": "user", "content": "find sources"}],
                "tools": [],
            },
            output={"role": "assistant", "content": "Searching."},
        ),
        _observation(
            id="p1",
            type="SPAN",
            name="retrieve",
            parent_observation_id="a1",
            start_time=_t(5),
        ),
        _observation(
            id="s2",
            type="TOOL",
            name="search",
            parent_observation_id="p1",
            start_time=_t(5),
            input={"q": "X"},
            output=[{"title": "A"}, {"title": "B"}],
        ),
        _observation(
            id="g3",
            type="GENERATION",
            name="answer",
            parent_observation_id="d1",
            start_time=_t(8),
            input=PLAN_INPUT,
            output={"role": "assistant", "content": "Here are two sources: A and B."},
        ),
        _observation(
            id="e1",
            type="EVALUATOR",
            name="helpfulness",
            parent_observation_id="d1",
            start_time=_t(9),
        ),
    ]


def planner_trace() -> Trace:
    """The planner is the trace's root."""
    return Trace(id="t1", session_id="s", observations=tuple(planner_observations()))


def fastapi_trace() -> Trace:
    """The same planner behind FastAPI, which records the web request as an empty root SPAN
    and an ``auth`` SPAN beside the planner."""
    request = _observation(
        id="r1", type="SPAN", name="POST /chat", start_time=_t(0), end_time=_t(11)
    )
    auth = _observation(
        id="m1", type="SPAN", name="auth", parent_observation_id="r1", start_time=_t(0)
    )
    return Trace(
        id="t1",
        session_id="s",
        observations=(request, auth, *planner_observations(parent_id="r1")),
    )
