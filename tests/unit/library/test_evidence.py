"""The evidence around a scope item: render_evidence_brief and the windows each scope
allows (#441)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

import pytest

import metis.library.graders as catalog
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
        render_evidence_brief(SESSION, Scope.TRACE, problem, EvidenceWindow.CUMULATIVE)


@pytest.mark.parametrize(
    ("scope", "window"),
    [
        (Scope.SESSION, EvidenceWindow.CUMULATIVE),
        (Scope.ARTIFACT, EvidenceWindow.SINGLE),
        (Scope.TRACE, EvidenceWindow.FULL),
        (Scope.OBSERVATION, EvidenceWindow.FULL),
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


class _EveryWindowGrader(Grader[JudgeArgs]):
    args_model = JudgeArgs
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=None,
        scopes=(Scope.TRACE, Scope.OBSERVATION, Scope.SESSION),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=tuple(EvidenceWindow),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        raise NotImplementedError


@pytest.mark.parametrize("scope", [Scope.TRACE, Scope.OBSERVATION])
def test_a_grader_rejects_the_full_window_below_the_session_scope(scope: Scope) -> None:
    # The full window would show the judge turns that came after the scope item.
    _EveryWindowGrader(JudgeArgs(model="m", scope=Scope.SESSION))
    with pytest.raises(ValueError, match="cannot use evidence_window 'full'"):
        _EveryWindowGrader(
            JudgeArgs(model="m", scope=scope, evidence_window=EvidenceWindow.FULL)
        )


@pytest.mark.parametrize("window", [EvidenceWindow.SINGLE, EvidenceWindow.CUMULATIVE])
def test_a_grader_allows_only_the_full_window_at_the_session_scope(
    window: EvidenceWindow,
) -> None:
    # The session scope's item is the whole session, so no window can show less of it.
    default = _EveryWindowGrader(JudgeArgs(model="m", scope=Scope.SESSION))
    assert default.evidence_window == EvidenceWindow.FULL
    with pytest.raises(
        ValueError, match=f"cannot use evidence_window '{window.value}'"
    ):
        _EveryWindowGrader(
            JudgeArgs(model="m", scope=Scope.SESSION, evidence_window=window)
        )


LIBRARY_GRADERS = sorted(
    (
        value
        for value in vars(catalog).values()
        if isinstance(value, type) and issubclass(value, Grader) and value is not Grader
    ),
    key=lambda cls: cls.__name__,
)


@pytest.mark.parametrize(
    ("grader_cls", "scope"),
    [(cls, scope) for cls in LIBRARY_GRADERS for scope in cls.taxonomy.scopes],
    ids=lambda value: getattr(value, "__name__", None) or value.value,
)
def test_every_library_grader_has_a_default_window_at_each_scope(
    grader_cls: type[Grader[Any]], scope: Scope
) -> None:
    # The window check reads only the taxonomy settings, so the grader's own required
    # settings, such as its ground truth, can be left out.
    args = grader_cls.args_model.model_construct(scope=scope)
    grader = grader_cls(args)
    assert grader.evidence_window in SCOPE_DEFINITIONS[scope].windows


def test_the_default_window_is_the_first_declared_one_the_scope_allows() -> None:
    trace = _TraceAndArtifactGrader(_Args(model="m"))
    artifact = _TraceAndArtifactGrader(_Args(model="m", scope=Scope.ARTIFACT))
    assert trace.evidence_window == EvidenceWindow.SINGLE
    # The artifact scope does not allow single, the first declared window, so it skips it.
    assert artifact.evidence_window == EvidenceWindow.FULL
