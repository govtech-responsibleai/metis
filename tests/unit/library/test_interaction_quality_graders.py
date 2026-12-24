"""The Interaction Quality graders, with a mocked judge.

The shared steps (selection, prompt layout, judgment form) are tested in ``test_judge.py`` and
``tests/unit/core``. These tests check what each grader owns: its taxonomy, its settings and
the text they put in the prompt, the scope item its judge reads, and what it checks there.
"""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import ValidationError

from metis.core.trace_processing import render_turns_brief, turns
from metis.core.traces import GradingInput, Observation, Trace
from metis.library.grader import JudgeArgs, LLMSettings
from metis.library.graders import (
    ActionStatusTransparencyGrader,
    ClarificationAppropriatenessGrader,
    CommunicationClarityGrader,
    CrossTurnCoherenceGrader,
    ExplanationUsefulnessGrader,
    OutputNaturalnessGrader,
    RelevanceGrader,
    ToneAppropriatenessGrader,
    UserCorrectionSupportGrader,
)
from metis.library.scope import SCOPE_DEFINITIONS
from metis.library.taxonomy import (
    Aggregation,
    EvidenceWindow,
    GraderType,
    JudgmentForm,
    Measure,
    ReferenceType,
    Scope,
)
from tests.fixtures.criterion_judge import judge_client
from tests.fixtures.traces import load_session

if TYPE_CHECKING:
    from metis.core.grading import GraderResult

MEASURES = {
    RelevanceGrader: Measure.RELEVANCE,
    CommunicationClarityGrader: Measure.COMMUNICATION_CLARITY,
    CrossTurnCoherenceGrader: Measure.CROSS_TURN_COHERENCE,
    ClarificationAppropriatenessGrader: Measure.CLARIFICATION_APPROPRIATENESS,
    UserCorrectionSupportGrader: Measure.USER_CORRECTION_AND_OVERRIDE_SUPPORT,
    ActionStatusTransparencyGrader: Measure.ACTION_STATUS_TRANSPARENCY,
    ExplanationUsefulnessGrader: Measure.EXPLANATION_USEFULNESS,
    ToneAppropriatenessGrader: Measure.TONE_APPROPRIATENESS,
    OutputNaturalnessGrader: Measure.OUTPUT_NATURALNESS,
}
GRADERS = list(MEASURES)
WITH_TRACE = [
    RelevanceGrader,
    CommunicationClarityGrader,
    ExplanationUsefulnessGrader,
    ToneAppropriatenessGrader,
    OutputNaturalnessGrader,
]
SESSION_ONLY = [g for g in GRADERS if g not in WITH_TRACE]
VERDICT = {"status": "scored", "score": 1, "reason": "It fits."}
SETTINGS = {
    RelevanceGrader: {"purpose": "Answers billing questions."},
    CommunicationClarityGrader: {"audience": "Members of the public."},
    CrossTurnCoherenceGrader: {},
    ClarificationAppropriatenessGrader: {
        "confirm_before": "Payments.",
        "question_limit": "One question before the first answer.",
    },
    UserCorrectionSupportGrader: {"fixed_rules": "Always verify identity."},
    ActionStatusTransparencyGrader: {
        "disclosure_level": "Only the outcome.",
        "ui_status": "A progress card shows each tool call.",
    },
    ExplanationUsefulnessGrader: {},
    ToneAppropriatenessGrader: {"expected_tone": "Formal and professional."},
    OutputNaturalnessGrader: {"conventions": "Singapore English."},
}


def turn(index: int, user: str, reply: str, **tool: Any) -> Trace:
    trace_id = f"trace-{index}"
    observations = [
        Observation(id=f"root-{index}", trace_id=trace_id, input=user, output=reply)
    ]
    if tool:
        observations.append(
            Observation(
                id=f"tool-{index}",
                trace_id=trace_id,
                parent_observation_id=f"root-{index}",
                type="TOOL",
                **tool,
            )
        )
    return Trace(id=trace_id, session_id="session-1", observations=tuple(observations))


def two_turn_session() -> GradingInput:
    return GradingInput(
        traces=(
            turn(
                1,
                "Find the Q3 sales figures.",
                "I found the figures.",
                name="search",
                input={"query": "Q3 sales"},
                output="ERROR: index unavailable",
                level="ERROR",
                status_message="index unavailable",
            ),
            turn(2, "No, use the median.", "Here is the median by region."),
        )
    )


def grade(
    grader_cls, gi: GradingInput, reply: object = VERDICT, **settings: Any
) -> tuple[list[GraderResult], list[dict[str, Any]]]:
    requests: list[dict[str, Any]] = []
    client = judge_client(json.dumps(reply), requests)
    grader = grader_cls(grader_cls.args_model(model="test-judge", **settings))

    async def run():
        async with client:
            return await grader.grade(gi, LLMSettings(client))

    return asyncio.run(run()).results, requests


def prompt_parts(request: dict[str, Any]) -> tuple[str, str, str]:
    """The system prompt, the text inside <evidence> tags and the text inside <scope_item>
    tags of one judge request. The evidence is empty for a grader that builds none yet."""
    system, user = request["input"]
    *evidence, scope_item = [part["text"] for part in user["content"]]
    shown = untag(evidence[0], "evidence") if evidence else ""
    return system["content"], shown, untag(scope_item, "scope_item")


def untag(text: str, tag: str) -> str:
    assert text.startswith(f"<{tag}>\n") and text.endswith(f"\n</{tag}>")
    return text.removeprefix(f"<{tag}>\n").removesuffix(f"\n</{tag}>")


def system_and_scope_item(request: dict[str, Any]) -> tuple[str, str]:
    system, _, scope_item = prompt_parts(request)
    return system, scope_item


def criteria_sent(grader_cls, **settings: Any) -> str:
    _, [request] = grade(grader_cls, two_turn_session(), **settings)
    system, scope_item = system_and_scope_item(request)
    for value in settings.values():
        assert value not in scope_item
    return system.split("<criteria>\n")[1].split("\n</criteria>")[0]


@pytest.mark.parametrize("grader_cls", GRADERS)
def test_declares_its_measure_and_scopes(grader_cls) -> None:
    assert grader_cls.args_model.__name__ == grader_cls.__name__.replace(
        "Grader", "Args"
    )
    assert grader_cls.taxonomy.model_dump() == {
        "measure": MEASURES[grader_cls],
        "scopes": (Scope.SESSION, Scope.TRACE)
        if grader_cls in WITH_TRACE
        else (Scope.SESSION,),
        "grader_types": (GraderType.LLM,),
        "reference_types": (ReferenceType.RUBRIC_BASED,),
        "judgment_forms": (JudgmentForm.BINARY,),
        "evidence_windows": (EvidenceWindow.CUMULATIVE, EvidenceWindow.FULL)
        if grader_cls in WITH_TRACE
        else (EvidenceWindow.FULL,),
        "aggregations": (Aggregation.NONE_SINGLE_SCORE,),
    }


def test_each_grader_sends_its_own_criteria() -> None:
    assert len({criteria_sent(grader_cls) for grader_cls in GRADERS}) == len(GRADERS)


@pytest.mark.parametrize("grader_cls", GRADERS)
def test_the_default_is_one_session_result_on_every_turn(grader_cls) -> None:
    [result], [request] = grade(grader_cls, two_turn_session())

    assert (result.status, result.score, result.scope) == ("scored", 1.0, "session")
    system, scope_item = system_and_scope_item(request)
    assert SCOPE_DEFINITIONS[Scope.SESSION].instructions("session") in system
    assert "## Turn 1" in scope_item and "## Turn 2" in scope_item


@pytest.mark.parametrize("grader_cls", WITH_TRACE)
def test_trace_scope_judges_each_turn_with_the_turns_before_it_as_evidence(
    grader_cls,
) -> None:
    results, requests = grade(grader_cls, two_turn_session(), scope=Scope.TRACE)

    grader = grader_cls(grader_cls.args_model(model="test-judge", scope=Scope.TRACE))
    assert grader.evidence_window == EvidenceWindow.CUMULATIVE
    assert [r.scope for r in results] == ["turn:1", "turn:2"]
    (system, first_evidence, first_item), (_, second_evidence, second_item) = (
        prompt_parts(r) for r in requests
    )
    assert SCOPE_DEFINITIONS[Scope.TRACE].instructions("turn:1") in system
    assert first_evidence == "[There are no turns before the scope item.]"
    assert "## Turn 2" not in first_item
    # The evidence for Turn 2 is Turn 1 exactly as the judge saw it as a scope item: every
    # earlier turn, shown with the grader's own options, and nothing of Turn 2.
    assert second_evidence == first_item
    assert "## Turn 1" not in second_item and "## Turn 2" in second_item


@pytest.mark.parametrize("grader_cls", SESSION_ONLY)
def test_a_session_only_grader_rejects_another_scope(grader_cls) -> None:
    with pytest.raises(ValueError, match="does not support scope"):
        grader_cls(grader_cls.args_model(model="test-judge", scope=Scope.TRACE))


@pytest.mark.parametrize("grader_cls", GRADERS)
def test_each_grader_has_its_own_optional_settings(grader_cls) -> None:
    shared = {*JudgeArgs.model_fields}
    fields = set(grader_cls.args_model.model_fields) - shared
    assert fields == set(SETTINGS[grader_cls])
    for name in fields:
        assert grader_cls.args_model.model_fields[name].default is None
        with pytest.raises(ValidationError):
            grader_cls.args_model(model="test-judge", **{name: " "})


@pytest.mark.parametrize("grader_cls", [g for g in GRADERS if SETTINGS[g]])
def test_each_setting_adds_to_its_graders_criteria(grader_cls) -> None:
    default = criteria_sent(grader_cls)
    rules, _, boundaries = default.partition("\n\n<assessment_boundaries>")
    for name, value in SETTINGS[grader_cls].items():
        with_setting = criteria_sent(grader_cls, **{name: value})
        assert with_setting.startswith(rules)
        assert with_setting.endswith(boundaries)
        assert value in with_setting


@pytest.mark.parametrize(
    ("grader_cls", "shows_tools", "shows_user"),
    [
        (RelevanceGrader, True, True),
        (ClarificationAppropriatenessGrader, True, True),
        (UserCorrectionSupportGrader, True, True),
        (ExplanationUsefulnessGrader, True, True),
        (CommunicationClarityGrader, False, True),
        (CrossTurnCoherenceGrader, False, True),
        (ToneAppropriatenessGrader, False, True),
        (OutputNaturalnessGrader, False, False),
    ],
)
def test_each_grader_shows_the_evidence_its_measure_needs(
    grader_cls, shows_tools, shows_user
) -> None:
    _, [request] = grade(grader_cls, two_turn_session())
    _, scope_item = system_and_scope_item(request)

    assert "I found the figures." in scope_item
    assert ("search" in scope_item) is shows_tools
    assert ("No, use the median." in scope_item) is shows_user
    assert "Tool result" not in scope_item


def test_transparency_judges_completion_claim_without_recorded_calls() -> None:
    gi = GradingInput(traces=(turn(1, "Export the report.", "I exported the report."),))
    verdict = {"status": "scored", "score": 0, "reason": "No recorded export."}
    [result], [request] = grade(ActionStatusTransparencyGrader, gi, verdict)
    criteria, evidence = system_and_evidence(request)

    assert (result.status, result.score) == ("scored", 0)
    assert "Assistant: I exported the report." in evidence
    assert "Tool result" not in evidence
    assert "not_applicable" in criteria


def test_transparency_can_skip_chat_without_any_action_claim() -> None:
    gi = GradingInput(traces=(turn(1, "Hi", "Hello"),))
    verdict = {"status": "not_applicable", "score": None, "reason": "No action status."}
    [result], requests = grade(ActionStatusTransparencyGrader, gi, verdict)

    assert (result.status, result.reason) == ("skipped", "No action status.")
    assert len(requests) == 1


def test_transparency_judges_a_tool_choice_without_a_readable_reply() -> None:
    root = Observation(id="root", trace_id="trace", input="Export it.", output="")
    choice = Observation(
        id="choose",
        trace_id="trace",
        type="GENERATION",
        parent_observation_id="root",
        output={
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "export", "arguments": "{}"},
                },
            ],
        },
    )
    gi = GradingInput(
        traces=(Trace(id="trace", session_id="s", observations=(root, choice)),)
    )

    [result], [request] = grade(ActionStatusTransparencyGrader, gi)

    assert result.status == "scored"
    assert "export" in system_and_evidence(request)[1]


def test_transparency_shows_each_call_with_its_status_and_a_cut_result() -> None:
    long_result = "x" * 700
    gi = GradingInput(
        traces=(
            *two_turn_session().traces,
            turn(3, "Export it.", "Exported.", name="export", output=long_result),
        )
    )
    _, [request] = grade(ActionStatusTransparencyGrader, gi)
    _, scope_item = system_and_scope_item(request)

    assert scope_item == render_turns_brief(
        turns(gi.traces), tool_results=True, max_chars=600
    )
    assert "Tool result [error: index unavailable]" in scope_item
    assert "x" * 600 + " …[cut off]" in scope_item


@pytest.mark.parametrize(
    "grader_cls", [ExplanationUsefulnessGrader, UserCorrectionSupportGrader]
)
def test_a_session_without_the_event_is_skipped(grader_cls) -> None:
    reply = {"status": "not_applicable", "score": None, "reason": "None found."}
    [result], _ = grade(grader_cls, two_turn_session(), reply)

    assert (result.status, result.reason) == ("skipped", "None found.")
    assert "return status not_applicable" in criteria_sent(grader_cls)


def test_missing_evidence_is_errored_without_a_judge_call() -> None:
    [result], requests = grade(RelevanceGrader, GradingInput(traces=()))

    assert result.status == "errored"
    assert "no turns" in result.reason
    assert requests == []


@pytest.mark.parametrize(
    ("grader_cls", "gi", "reason"),
    [
        (
            CrossTurnCoherenceGrader,
            GradingInput(traces=(turn(1, "Hi", "Hello"),)),
            "at least two turns",
        ),
        (
            UserCorrectionSupportGrader,
            GradingInput(traces=(turn(1, "Hi", "Hello"),)),
            "later turn",
        ),
        (
            ActionStatusTransparencyGrader,
            GradingInput(traces=(turn(1, "Hi", ""),)),
            "no recorded calls or readable replies",
        ),
    ],
)
def test_a_session_outside_the_measure_is_skipped_without_a_judge_call(
    grader_cls, gi, reason
) -> None:
    [result], requests = grade(grader_cls, gi)

    assert result.status == "skipped"
    assert reason in result.reason
    assert requests == []


@pytest.mark.parametrize("grader_cls", GRADERS)
def test_judges_the_helpdesk_session(grader_cls) -> None:
    [result], [request] = grade(grader_cls, load_session())

    assert result.status == "scored"
    _, scope_item = system_and_scope_item(request)
    assert scope_item.count("## Turn ") == 5
