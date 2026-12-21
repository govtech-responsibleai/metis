"""The evidence around a scope item: render_evidence_brief and the windows each scope
allows (#441)."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

import pytest

from metis.core.trace_processing import Problem, render_turns_brief, turns
from metis.core.traces import GradingInput
from metis.library.grader import Grader, JudgeArgs
from metis.library.scope import (
    SCOPE_DEFINITIONS,
    ArtifactArgs,
    render_evidence_brief,
)
from metis.library.taxonomy import (
    Aggregation,
    EvidenceWindow,
    GraderTaxonomy,
    GraderType,
    JudgmentForm,
    ReferenceType,
    Scope,
)
from tests.fixtures.evidence_session import two_turn_session
from tests.fixtures.sections_session import planner_trace

if TYPE_CHECKING:
    from metis.core.grading import GradingOutput
    from metis.library.grader import LLMSettings

SESSION = two_turn_session()
FIRST, SECOND = turns(SESSION.traces)


def _observation(turn, observation_id: str):
    return turn, next(o for o in turn.observations if o.id == observation_id)


@pytest.mark.parametrize("scope", [Scope.TRACE, Scope.OBSERVATION])
def test_the_single_window_says_only_the_scope_item_is_shown(scope: Scope) -> None:
    selected = (SECOND,) if scope == Scope.TRACE else _observation(SECOND, "f2")
    assert render_evidence_brief(SESSION, scope, selected, EvidenceWindow.SINGLE) == (
        "[Only the scope item is shown. The rest of the session is not.]"
    )


def test_cumulative_at_the_trace_scope_shows_every_earlier_turn() -> None:
    evidence = render_evidence_brief(
        SESSION, Scope.TRACE, (SECOND,), EvidenceWindow.CUMULATIVE
    )
    assert evidence == render_turns_brief((FIRST,), tool_results=True)
    first = render_evidence_brief(
        SESSION, Scope.TRACE, (FIRST,), EvidenceWindow.CUMULATIVE
    )
    assert first == "[There are no turns before the scope item.]"


def test_full_at_the_trace_scope_marks_the_judged_turn() -> None:
    evidence = render_evidence_brief(
        SESSION, Scope.TRACE, (FIRST,), EvidenceWindow.FULL
    )
    later = render_turns_brief((SECOND,), tool_results=True)
    assert evidence == (
        f"## Turn 1\n\n[The judged turn, shown in <scope_item>.]\n\n{later}"
    )


def test_cumulative_at_the_observation_scope_stops_at_the_judged_observation() -> None:
    evidence = render_evidence_brief(
        SESSION,
        Scope.OBSERVATION,
        _observation(SECOND, "f2"),
        EvidenceWindow.CUMULATIVE,
    )
    earlier = render_turns_brief((FIRST,), tool_results=True)
    # The judged turn's reply came after the tool run, so it is left out.
    assert evidence == (
        f"{earlier}\n\n## Turn 2\n\n"
        '### User message (type: "SPAN", id: "r2")\n- User: q2'
    )


def test_cumulative_for_an_agent_shows_the_work_that_led_to_its_output() -> None:
    session = GradingInput(traces=(planner_trace(),))
    (turn,) = turns(session.traces)
    evidence = render_evidence_brief(
        session, Scope.OBSERVATION, _observation(turn, "a1"), EvidenceWindow.CUMULATIVE
    )
    assert "- Tool search (researcher)" in evidence
    assert "researcher returned" not in evidence
    assert "### Assistant reply" not in evidence


def test_full_at_the_observation_scope_marks_the_judged_observation() -> None:
    evidence = render_evidence_brief(
        SESSION, Scope.OBSERVATION, _observation(SECOND, "f2"), EvidenceWindow.FULL
    )
    assert (
        '#### Observation (type: "TOOL", name: "fetch", id: "f2", ancestors: root, '
        'parent_id: "r2")\n'
        "[The judged observation, shown in <scope_item>.]\n\n"
    ) in evidence
    assert "Tool fetch" not in evidence
    assert evidence.endswith("- Assistant: a2")


def test_the_session_scope_says_the_whole_session_is_in_the_scope_item() -> None:
    selected = (FIRST, SECOND)
    assert render_evidence_brief(
        SESSION, Scope.SESSION, selected, EvidenceWindow.FULL
    ) == ("[The whole session is shown in <scope_item>.]")


def test_the_artifact_scope_shows_the_whole_conversation_with_no_marker() -> None:
    evidence = render_evidence_brief(
        SESSION, Scope.ARTIFACT, "report.pdf", EvidenceWindow.FULL
    )
    assert evidence == render_turns_brief((FIRST, SECOND), tool_results=True)


def test_the_graders_display_options_reach_the_evidence() -> None:
    evidence = render_evidence_brief(
        SESSION,
        Scope.TRACE,
        (SECOND,),
        EvidenceWindow.CUMULATIVE,
        dialogue_only=True,
    )
    assert evidence == "## Turn 1\nUser: q1\nAssistant: a1"


def test_a_scope_item_that_is_a_problem_is_refused() -> None:
    problem = Problem(kind="missing", detail="no reply")
    with pytest.raises(ValueError, match="judge is not called"):
        render_evidence_brief(SESSION, Scope.TRACE, problem, EvidenceWindow.FULL)


@pytest.mark.parametrize(
    ("scope", "window"),
    [
        (Scope.SESSION, EvidenceWindow.CUMULATIVE),
        (Scope.ARTIFACT, EvidenceWindow.SINGLE),
    ],
)
def test_a_window_the_scope_does_not_allow_is_refused(
    scope: Scope, window: EvidenceWindow
) -> None:
    assert window not in SCOPE_DEFINITIONS[scope].windows
    with pytest.raises(ValueError, match="does not allow"):
        render_evidence_brief(SESSION, scope, (FIRST,), window)


@pytest.mark.parametrize(
    ("scope", "label", "named"),
    [
        (Scope.TRACE, "turn:3", "Judge Turn 3 inside <scope_item>"),
        (Scope.OBSERVATION, "turn:2/observation:g", "observation from Turn 2"),
        (Scope.ARTIFACT, "artifact:a.pdf", "the attached file a.pdf inside"),
    ],
)
def test_the_instructions_name_the_scope_item(
    scope: Scope, label: str, named: str
) -> None:
    assert named in SCOPE_DEFINITIONS[scope].instructions(label)


class _Args(JudgeArgs, ArtifactArgs):
    pass


class _TraceAndArtifactGrader(Grader[_Args]):
    args_model = _Args
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=None,
        scopes=(Scope.TRACE, Scope.ARTIFACT),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(EvidenceWindow.SINGLE, EvidenceWindow.FULL),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        raise NotImplementedError


def test_a_grader_rejects_a_window_its_scope_does_not_allow() -> None:
    _TraceAndArtifactGrader(_Args(model="m"))
    _TraceAndArtifactGrader(
        _Args(model="m", scope=Scope.ARTIFACT, evidence_window=EvidenceWindow.FULL)
    )
    with pytest.raises(ValueError, match="cannot use evidence_window 'single'"):
        _TraceAndArtifactGrader(
            _Args(
                model="m", scope=Scope.ARTIFACT, evidence_window=EvidenceWindow.SINGLE
            )
        )


def test_the_default_window_is_the_first_declared_one_the_scope_allows() -> None:
    trace = _TraceAndArtifactGrader(_Args(model="m"))
    artifact = _TraceAndArtifactGrader(_Args(model="m", scope=Scope.ARTIFACT))
    assert trace.evidence_window == EvidenceWindow.SINGLE
    # The artifact scope does not allow single, the first declared window, so it skips it.
    assert artifact.evidence_window == EvidenceWindow.FULL
