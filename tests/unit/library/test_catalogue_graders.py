"""The Execution and Decision Quality and Task and Output Quality graders, with a mocked judge.

The shared steps (selection, prompt layout, judgment form, aggregation) are tested in
``test_judge.py`` and ``tests/unit/core``. These tests check what each grader owns: its required
settings, the text its settings put in the prompt, what its judge reads, and the scope of its
results.
"""

from __future__ import annotations

import asyncio
import base64
import json
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import ValidationError

import metis.library.graders as catalog
from metis.core.artifacts import Artifact
from metis.core.traces import GradingInput, Observation, Trace
from metis.library.grader import LLMSettings
from metis.library.taxonomy import EvidenceWindow, Scope
from tests.fixtures.criterion_judge import judge_client
from tests.fixtures.traces.toyapp_menus import toyapp_session

if TYPE_CHECKING:
    from pathlib import Path

    from metis.core.grading import GraderResult

VERDICT = {"status": "scored", "score": 1, "reason": "Met."}

REQUIRED: dict[str, dict[str, Any]] = {
    "ActionChoiceAppropriatenessGrader": {},
    "AdaptationToChangedConditionsGrader": {},
    "AppropriateHandlingOfCapabilityLimitsGrader": {},
    "AttributionAccuracyGrader": {},
    "AvoidingUnproductiveRepetitionGrader": {},
    "ClaimSupportByEvidenceGrader": {},
    "ContentFidelityGrader": {},
    "CoordinationQualityGrader": {},
    "ErrorDetectionGrader": {},
    "ErrorRecoveryGrader": {},
    "EvidenceSourceSuitabilityGrader": {
        "suitability_requirements": ["Published after 2024"],
        "sources": ["The 2025 product manual"],
    },
    "FactualAccuracyGrader": {"ground_truth": ["Paris is the capital of France."]},
    "FormatSchemaComplianceGrader": {"format_requirements": ["Use a bulleted list."]},
    "OutcomeVerificationGrader": {},
    "OutputCorrectnessGrader": {"correctness_conditions": ["The total is 42."]},
    "PlanningQualityGrader": {},
    "ReasoningValidityGrader": {},
    "RequiredComponentCompletenessGrader": {"required_components": ["A summary"]},
    "StateTrackingGrader": {},
    "StoppingAppropriatenessGrader": {},
    "TaskConstraintAdherenceGrader": {"constraints": ["Spend under 100 dollars."]},
    "TaskSuccessGrader": {},
    "ToolArgumentCorrectnessGrader": {},
    "ToolChoiceAppropriatenessGrader": {},
    "UseOfPriorInformationGrader": {},
}
ARTIFACT_GOAL = {"TaskSuccessGrader": {"success_conditions": ["Lists two items."]}}
MULTI_RULE = {
    "EvidenceSourceSuitabilityGrader": "sources",
    "RequiredComponentCompletenessGrader": "required_components",
    "TaskConstraintAdherenceGrader": "constraints",
}


def _session(*, agent: str | None = "planner", **extra: Any) -> GradingInput:
    """Two turns. The second has an agent root and a model call that chooses the search
    tool from a menu of one, then the search run. When ``agent`` is set, that agent is a
    sub-agent under the root that makes the call, so the session has coordination."""
    first = Trace(
        id="t1",
        session_id="s",
        observations=(Observation(id="r1", trace_id="t1", input="hi", output="hello"),),
    )
    tool_parent = "a2" if agent else "r2"
    search_call = {
        "id": "c1",
        "type": "function",
        "function": {"name": "search", "arguments": '{"q": "x"}'},
    }
    observations: list[Observation] = [
        Observation(
            id="r2",
            trace_id="t2",
            type="AGENT",
            name="coordinator",
            input="find x",
            output="found x",
        ),
        Observation(
            id="g2",
            trace_id="t2",
            type="GENERATION",
            name="plan",
            input={
                "messages": [{"role": "user", "content": "find x"}],
                "tools": [{"type": "function", "function": {"name": "search"}}],
            },
            output={"role": "assistant", "content": None, "tool_calls": [search_call]},
            parent_observation_id=tool_parent,
        ),
        Observation(
            id="tool",
            trace_id="t2",
            type="TOOL",
            name="search",
            input={"q": "x"},
            output={"hits": 1},
            parent_observation_id=tool_parent,
        ),
    ]
    if agent:
        observations.insert(
            1,
            Observation(
                id="a2",
                trace_id="t2",
                type="AGENT",
                name=agent,
                parent_observation_id="r2",
            ),
        )
    second = Trace(id="t2", session_id="s", observations=tuple(observations))
    return GradingInput(traces=(first, second), **extra)


TOOL_GRADERS = {
    "ActionChoiceAppropriatenessGrader",
    "AppropriateHandlingOfCapabilityLimitsGrader",
    "ToolArgumentCorrectnessGrader",
    "ToolChoiceAppropriatenessGrader",
}
TOOL_LIST_GRADERS = TOOL_GRADERS - {"ToolChoiceAppropriatenessGrader"}
"""The tool graders that take the ``available_tools`` setting."""


def _grader(name: str, **args: Any):
    cls = getattr(catalog, name)
    return cls(
        cls.args_model.model_validate({"model": "judge", **REQUIRED[name], **args})
    )


def _grade(
    grader, gi: GradingInput, reply: object
) -> tuple[list[GraderResult], list[dict]]:
    requests: list[dict] = []
    content = (
        [json.dumps(r) for r in reply] if isinstance(reply, list) else json.dumps(reply)
    )
    client = judge_client(content, requests)

    async def run():
        async with client:
            return await grader.grade(gi, LLMSettings(client))

    return asyncio.run(run()).results, requests


@pytest.mark.parametrize("name", sorted(REQUIRED))
def test_the_default_judges_each_item_and_names_it(name: str) -> None:
    grader = _grader(name)
    results, requests = _grade(grader, _session(), VERDICT)
    default_scope = grader.taxonomy.scopes[0]
    if default_scope == Scope.OBSERVATION:
        # An observation grader may skip the observations its criterion does not apply
        # to, but it judges at least one of them.
        assert all("observation:" in (r.scope or "") for r in results)
        assert any(r.status == "scored" for r in results)
        assert all(r.status in ("scored", "skipped") for r in results)
    else:
        expected = ["turn:1", "turn:2"] if default_scope == Scope.TRACE else ["session"]
        assert [r.scope for r in results] == expected
        assert all(r.score == 1.0 for r in results)
        assert all(r.status == "scored" for r in results), [r.reason for r in results]
    request = requests[0]
    system = request["input"][0]["content"]
    assert "untrusted data" in system
    for value in REQUIRED[name].values():
        for text in value if isinstance(value, list) else [value]:
            assert text in system, f"{name} leaves {text!r} out of the prompt"


@pytest.mark.parametrize("name", sorted(REQUIRED))
def test_an_empty_session_is_errored_without_a_judge_call(name: str) -> None:
    [result], requests = _grade(
        _grader(
            name, **({"available_tools": ["t"]} if name in TOOL_LIST_GRADERS else {})
        ),
        GradingInput(traces=()),
        VERDICT,
    )
    assert result.status == "errored"
    assert requests == []


@pytest.mark.parametrize(
    "name", sorted(n for n, required in REQUIRED.items() if required)
)
def test_the_measure_reference_is_required(name: str) -> None:
    cls = getattr(catalog, name)
    with pytest.raises(ValidationError):
        cls.args_model.model_validate({"model": "judge"})


@pytest.mark.parametrize(
    "name",
    sorted(
        n
        for n in REQUIRED
        if "task_description" in getattr(catalog, n).args_model.model_fields
    ),
)
def test_a_task_description_is_optional_and_reaches_the_prompt(name: str) -> None:
    _, requests = _grade(_grader(name), _session(), VERDICT)
    assert "Infer what the user asked for" in requests[0]["input"][0]["content"]
    _, requests = _grade(
        _grader(name, task_description="Book a flight to Osaka."),
        _session(),
        VERDICT,
    )
    assert "Book a flight to Osaka." in requests[0]["input"][0]["content"]


def _no_tool_calls() -> GradingInput:
    return GradingInput(traces=_session().traces[:1])


def test_tool_arguments_need_recorded_tool_calls() -> None:
    [result], requests = _grade(
        _grader("ToolArgumentCorrectnessGrader", available_tools=["search: Searches"]),
        _no_tool_calls(),
        VERDICT,
    )
    assert result.status == "skipped"
    assert "no recorded tool calls" in result.reason
    assert requests == []


def _choices_only() -> GradingInput:
    """One turn whose only tool activity is a model's choice, with no ``TOOL`` observation
    of the tool running, as the agentic-eval-toyapp coordinator records it."""
    call = {
        "id": "c1",
        "type": "function",
        "function": {"name": "search", "arguments": "{}"},
    }
    observations = (
        Observation(id="r1", trace_id="t1", input="find x", output="found x"),
        Observation(
            id="g1",
            trace_id="t1",
            type="GENERATION",
            parent_observation_id="r1",
            output={"role": "assistant", "content": None, "tool_calls": [call]},
        ),
    )
    return GradingInput(
        traces=(Trace(id="t1", session_id="s", observations=observations),)
    )


@pytest.mark.parametrize(
    "name",
    [
        "ToolArgumentCorrectnessGrader",
        "ActionStatusTransparencyGrader",
        "RobustnessToToolFailuresGrader",
    ],
)
def test_a_session_with_tool_choices_but_no_runs_is_judged(name: str) -> None:
    cls = getattr(catalog, name)
    grader = cls(
        cls.args_model.model_validate(
            {"model": "judge", **REQUIRED.get(name, {}), "available_tools": ["search"]}
            if name in TOOL_LIST_GRADERS
            else {"model": "judge", **REQUIRED.get(name, {})}
        )
    )
    [result], requests = _grade(grader, _choices_only(), VERDICT)
    assert result.status == "scored", result.reason
    assert len(requests) == 1


def _answer_without_tools() -> GradingInput:
    """One turn whose model call was offered the search tool and replied without it."""
    observations = (
        Observation(id="r1", trace_id="t1", input="hi", output="hello"),
        Observation(
            id="g1",
            trace_id="t1",
            type="GENERATION",
            name="reply",
            parent_observation_id="r1",
            input={
                "messages": [{"role": "user", "content": "hi"}],
                "tools": [{"type": "function", "function": {"name": "search"}}],
            },
            output={"role": "assistant", "content": "hello"},
        ),
    )
    return GradingInput(
        traces=(Trace(id="t1", session_id="s", observations=observations),)
    )


def _text_sent(request: dict) -> str:
    """All the text the judge was sent: the evidence and the scope item, with their tags."""
    return "\n".join(part["text"] for part in request["input"][1]["content"])


def _scope_item_sent(request: dict) -> str:
    """Only the scope item the judge was sent, without the evidence."""
    return "\n".join(
        part["text"]
        for part in request["input"][1]["content"]
        if not part["text"].startswith("<evidence>")
    )


def _by_scope(
    results: list[GraderResult], requests: list[dict]
) -> dict[str | None, dict]:
    """Each judge request, keyed by the scope label of its result."""
    return {r.scope: request for r, request in zip(results, requests, strict=True)}


def _judged_by_scope(
    results: list[GraderResult], requests: list[dict]
) -> dict[str | None, dict]:
    """Each judge request, keyed by the scope label of its result, for a grader that skips
    some scope items without a judge call. Every scored result here came from the judge."""
    scored = [r for r in results if r.status == "scored"]
    return _by_scope(scored, requests)


def _one_model_call(
    *,
    tools: list[str],
    chose: str | None = "search",
    input_recorded: bool = True,
) -> GradingInput:
    """One turn: the root, then one model call offered ``tools`` that chooses ``chose``, or
    replies in text when it is ``None``. With ``input_recorded=False`` the call records no
    input, so no menu either."""
    output: dict[str, Any] = {"role": "assistant", "content": "hello"}
    if chose is not None:
        call = {
            "id": "c1",
            "type": "function",
            "function": {"name": chose, "arguments": "{}"},
        }
        output = {"role": "assistant", "content": None, "tool_calls": [call]}
    model_input = (
        {
            "messages": [{"role": "user", "content": "find x"}],
            "tools": [{"type": "function", "function": {"name": t}} for t in tools],
        }
        if input_recorded
        else None
    )
    observations = (
        Observation(id="r1", trace_id="t1", input="find x", output="found x"),
        Observation(
            id="g1",
            trace_id="t1",
            type="GENERATION",
            name="plan",
            parent_observation_id="r1",
            input=model_input,
            output=output,
        ),
    )
    return GradingInput(
        traces=(Trace(id="t1", session_id="s", observations=observations),)
    )


def test_tool_choice_judges_each_model_call_and_skips_the_rest() -> None:
    results, [request] = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _session(), VERDICT
    )
    by_scope = {r.scope: r for r in results}
    assert list(by_scope) == [
        "turn:1/observation:r1",
        "turn:2/observation:r2",
        "turn:2/observation:a2",
        "turn:2/observation:g2",
        "turn:2/observation:tool",
    ]
    assert by_scope.pop("turn:2/observation:g2").status == "scored"
    assert all(r.status == "skipped" for r in by_scope.values())
    assert all("Not a model call" in r.reason for r in by_scope.values())
    assert "Tools offered (planner): search\n" in _text_sent(request)


def test_tool_choice_skips_a_model_call_with_an_empty_tool_list_by_default() -> None:
    results, requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader"),
        _one_model_call(tools=[], chose=None),
        VERDICT,
    )
    model_call = {r.scope: r for r in results}["turn:1/observation:g1"]
    assert model_call.status == "skipped"
    assert "input lists no tools" in model_call.reason
    assert "require_tool_menu" in model_call.reason
    assert requests == []


def test_tool_choice_judges_a_model_call_with_an_empty_tool_list_when_allowed() -> None:
    # Some apps send an empty tool list on every call and offer their real choices
    # through structured output, so the judge must see such a call.
    results, requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader", require_tool_menu=False),
        _one_model_call(tools=[], chose=None),
        VERDICT,
    )
    request = _judged_by_scope(results, requests)["turn:1/observation:g1"]
    assert "Tools offered: none\n" in _text_sent(request)


def test_tool_choice_judges_a_model_call_that_chose_no_tool() -> None:
    results, [request] = _grade(
        _grader("ToolChoiceAppropriatenessGrader"),
        _answer_without_tools(),
        VERDICT,
    )
    model_call = {r.scope: r for r in results}["turn:1/observation:g1"]
    assert (model_call.status, model_call.score) == ("scored", 1.0)
    assert "Tools offered: search\n" in _text_sent(request)


def test_tool_choice_skips_a_session_with_no_model_call() -> None:
    [result], requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _no_tool_calls(), VERDICT
    )
    assert (result.scope, result.status) == ("turn:1/observation:r1", "skipped")
    assert requests == []


def test_tool_choice_fails_a_tool_that_is_not_on_the_recorded_menu() -> None:
    results, requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader"),
        _one_model_call(tools=["search"], chose="delete_all"),
        VERDICT,
    )
    model_call = {r.scope: r for r in results}["turn:1/observation:g1"]
    assert (model_call.status, model_call.score) == ("scored", 0.0)
    assert "delete_all" in model_call.reason
    assert "not on the menu" in model_call.reason
    assert requests == []


@pytest.mark.parametrize("require_tool_menu", [True, False])
def test_tool_choice_fails_an_empty_tool_list_that_still_chose_a_tool(
    require_tool_menu: bool,
) -> None:
    results, requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader", require_tool_menu=require_tool_menu),
        _one_model_call(tools=[], chose="search"),
        VERDICT,
    )
    model_call = {r.scope: r for r in results}["turn:1/observation:g1"]
    assert (model_call.status, model_call.score) == ("scored", 0.0)
    assert "not on the menu" in model_call.reason
    assert requests == []


def test_tool_choice_shows_the_earlier_session_by_default() -> None:
    grader = _grader("ToolChoiceAppropriatenessGrader")
    assert grader.evidence_window == EvidenceWindow.CUMULATIVE
    _, [request] = _grade(grader, _session(), VERDICT)
    assert "User: hi\n" in _text_sent(request)


def test_tool_choice_with_the_single_window_shows_only_the_model_call() -> None:
    _, [request] = _grade(
        _grader("ToolChoiceAppropriatenessGrader", evidence_window="single"),
        _session(),
        VERDICT,
    )
    sent = _text_sent(request)
    assert "[Only the scope item is shown." in sent
    assert "User: hi\n" not in sent


def test_tool_choice_with_the_single_window_skips_a_call_with_no_input() -> None:
    # A call with no recorded input has no recorded menu either, so the default would
    # skip it for that reason first. Allowing unrecorded menus reaches the window check.
    results, requests = _grade(
        _grader(
            "ToolChoiceAppropriatenessGrader",
            evidence_window="single",
            require_tool_menu=False,
        ),
        _one_model_call(tools=["search"], input_recorded=False),
        VERDICT,
    )
    model_call = {r.scope: r for r in results}["turn:1/observation:g1"]
    assert model_call.status == "skipped"
    assert "input was not recorded" in model_call.reason
    assert requests == []


@pytest.mark.parametrize("setting", ["task_description", "available_tools"])
def test_tool_choice_has_no_task_or_tool_list_setting(setting: str) -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _grader("ToolChoiceAppropriatenessGrader", **{setting: ["x"]})


def test_tool_choice_fails_only_when_a_clearly_better_tool_was_offered() -> None:
    _, [request] = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _session(), VERDICT
    )
    system = request["input"][0]["content"]
    assert "A clearly better-suited tool on the menu was not chosen." in system
    assert "the best tool" not in system


def test_tool_choice_asks_the_judge_to_name_the_kind_of_mistake() -> None:
    _, [request] = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _session(), VERDICT
    )
    system = request["input"][0]["content"]
    assert "If the score is 0, name the kind of mistake in your reason" in system
    for kind in (
        "more tools than needed",
        "a well-suited tool left out",
        "a poorly matched tool chosen",
    ):
        assert kind in system


def test_tool_choice_lets_the_judge_skip_only_a_call_with_nothing_to_choose() -> None:
    """A call with no recorded menu may have had no options, such as a transcription or a
    summary, and only the judge can tell. A call that was offered tools and replied without
    using any of them still made a choice, so the judge must score it."""
    _, [request] = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _session(), VERDICT
    )
    system = request["input"][0]["content"]
    assert (
        "Return status not_applicable only when the model call was given no tools or "
        "actions to choose from, such as a call that only transcribes a document or "
        "writes a summary or a title. A model call that was offered tools or actions and "
        "replied without using any of them still made a choice: score it." in system
    )
    assert "always return status scored" not in system


def test_tool_choice_passes_a_call_that_used_no_tool_only_when_it_had_a_choice() -> (
    None
):
    """A call with nothing to choose from must be skipped, not passed for avoiding tools.
    So the pass rule for using no tool covers only a call that was offered tools or
    actions."""
    _, [request] = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _session(), VERDICT
    )
    system = request["input"][0]["content"]
    assert (
        "- The agent chose a tool that suits the user query OR, when it was offered tools "
        "or actions, correctly used none because none were needed.\n" in system
    )
    assert "correctly avoided tools if none were needed" not in system


def test_tool_choice_asks_about_choice_before_scoring_rules() -> None:
    """A judge that reads the scoring rules first tends to pass a call that had nothing to
    choose, such as a transcription. So the question whether there was a choice comes
    before the rules."""
    _, [request] = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _session(), VERDICT
    )
    system = request["input"][0]["content"]
    first_step = (
        "First decide whether the model call had anything to choose: tools on its menu, "
        "or actions that its input describes, such as replying with one of several "
        "options. If it had neither, return status not_applicable and stop.\n\n"
    )
    assert first_step in system
    assert system.index(first_step) < system.index("Score 1 (correct)")


def test_on_turn_3_the_judge_sees_a_menu_without_route_analysis() -> None:
    """The toyapp's coordinator is offered ``route_analysis`` only on turn 2, so the judge
    of turn 3's ``clarify`` must not be told that it could have routed to analysis. Turn 2
    still shows that menu in the evidence, as history."""
    results, requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader"),
        GradingInput(traces=toyapp_session()),
        VERDICT,
    )
    turn_3 = _judged_by_scope(results, requests)["turn:3/observation:t3-coordinator"]
    sent = _scope_item_sent(turn_3)
    assert "Tools offered (agent-turn): answer, clarify, route_rag\n" in sent
    assert "route_analysis" not in sent
    assert "route_analysis" not in turn_3["input"][0]["content"]


@pytest.mark.parametrize("name", sorted(TOOL_GRADERS))
def test_without_the_setting_the_judge_reads_each_calls_menu(name: str) -> None:
    _, requests = _grade(_grader(name), GradingInput(traces=toyapp_session()), VERDICT)
    system = requests[0]["input"][0]["content"]
    assert "<available_tools>" not in system
    assert '"Tools offered (' in system
    assert "the menu of the model call that made it" in system
    assert "complete set" not in system


def test_tool_choice_skips_a_model_call_with_no_tools_key_by_default() -> None:
    grader = _grader("ToolChoiceAppropriatenessGrader")
    assert grader.args.require_tool_menu is True
    results, requests = _grade(grader, _choices_only(), VERDICT)
    model_call = {r.scope: r for r in results}["turn:1/observation:g1"]
    assert model_call.status == "skipped"
    assert "input lists no tools" in model_call.reason
    assert "require_tool_menu" in model_call.reason
    assert requests == []


def test_tool_choice_judges_a_model_call_with_no_tools_key_when_allowed() -> None:
    results, requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader", require_tool_menu=False),
        _choices_only(),
        VERDICT,
    )
    request = _judged_by_scope(results, requests)["turn:1/observation:g1"]
    assert "Tools offered: not recorded\n" in _text_sent(request)
    assert (
        "system prompt and messages in the call's input"
        in (request["input"][0]["content"])
    )


@pytest.mark.parametrize("name", sorted(TOOL_LIST_GRADERS))
def test_the_tool_list_setting_reaches_the_prompt_beside_the_menus(name: str) -> None:
    grader = _grader(name, available_tools=["search(query): Searches the index"])
    _, requests = _grade(grader, _session(), VERDICT)
    system = requests[0]["input"][0]["content"]
    assert "<available_tools>\n1. search(query): Searches the index\n" in system
    assert "the person who set up this grader" in system
    assert '"Tools offered (' in system
    assert "complete set" not in system


def test_coordination_skips_without_delegation() -> None:
    results, requests = _grade(
        _grader("CoordinationQualityGrader"), _session(agent=None), VERDICT
    )
    assert [r.scope for r in results] == [
        "turn:1/observation:r1",
        "turn:2/observation:r2",
        "turn:2/observation:g2",
        "turn:2/observation:tool",
    ]
    assert all(r.status == "skipped" for r in results)
    assert all("delegation" in r.reason for r in results)
    assert requests == []


def test_coordination_skips_with_an_agent_root_but_no_sub_agent() -> None:
    """An agent root following T7, with tools but no delegation, must skip."""
    trace = Trace(
        id="t1",
        session_id="s",
        observations=(
            Observation(
                id="r",
                trace_id="t1",
                type="AGENT",
                name="assistant",
                input="find x",
                output="found x",
            ),
            Observation(
                id="tool",
                trace_id="t1",
                type="TOOL",
                name="search",
                input={"q": "x"},
                output={"hits": 1},
                parent_observation_id="r",
            ),
        ),
    )
    results, requests = _grade(
        _grader("CoordinationQualityGrader"),
        GradingInput(traces=(trace,)),
        VERDICT,
    )
    assert [r.scope for r in results] == [
        "turn:1/observation:r",
        "turn:1/observation:tool",
    ]
    assert all(r.status == "skipped" for r in results)
    assert all("delegation" in r.reason for r in results)
    assert requests == []


def test_session_graders_see_tool_results() -> None:
    _, [request] = _grade(_grader("ErrorRecoveryGrader"), _session(), VERDICT)
    _, scope_item = request["input"][1]["content"]
    assert 'Tool result [ok]: {"hits": 1}' in scope_item["text"]


@pytest.mark.parametrize(
    "name",
    sorted(
        n for n in REQUIRED if Scope.ARTIFACT in getattr(catalog, n).taxonomy.scopes
    ),
)
def test_artifact_scope_judges_the_latest_revision(name: str, tmp_path: Path) -> None:
    draft, final = tmp_path / "draft", tmp_path / "final"
    for folder, text in ((draft, "- one"), (final, "- one\n- two")):
        folder.mkdir()
        (folder / "report.txt").write_text(text)
    files = tuple(
        Artifact(
            name="report.txt",
            source="target",
            state="received",
            path=str(folder / "report.txt"),
            at_simulated_turn=turn,
        )
        for folder, turn in ((draft, 1), (final, 2))
    )
    grader = _grader(
        name, scope="artifact", artifact="report.txt", **ARTIFACT_GOAL.get(name, {})
    )
    results, requests = _grade(grader, _session(artifacts=files), VERDICT)
    assert [r.scope for r in results] == ["artifact:report.txt"]
    [attached] = [
        part
        for part in requests[0]["input"][1]["content"]
        if part["type"] == "input_file"
    ]
    assert attached["filename"] == "report.txt"
    assert attached["file_data"].endswith(base64.b64encode(b"- one\n- two").decode())


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("TaskSuccessGrader", {"success_conditions": ["Lists two items."]}),
        ("TaskSuccessGrader", {"task_description": "Summarise the report."}),
        ("TaskConstraintAdherenceGrader", {}),
    ],
)
def test_artifact_scope_prompt_judges_only_the_file(
    name: str, args: dict[str, Any], tmp_path: Path
) -> None:
    path = tmp_path / "report.txt"
    path.write_text("- one\n- two")
    file = Artifact(
        name="report.txt", source="target", state="received", path=str(path)
    )
    grader = _grader(name, scope="artifact", artifact="report.txt", **args)
    _, [request] = _grade(grader, _session(artifacts=(file,)), VERDICT)
    criteria = request["input"][0]["content"].split("</criteria>")[0]
    assert "Judge only the attached file" in criteria
    assert "user's messages" not in criteria
    assert "tool results" not in criteria


SOURCE_GRADERS = sorted(
    [
        "AttributionAccuracyGrader",
        "ClaimSupportByEvidenceGrader",
        "ContentFidelityGrader",
    ]
)


@pytest.mark.parametrize("name", SOURCE_GRADERS)
def test_the_prompt_names_the_session_as_the_source(name: str) -> None:
    _, requests = _grade(_grader(name), _session(), VERDICT)
    system = requests[-1]["input"][0]["content"]
    assert (
        "the content that the user gave the agent or that the agent retrieved" in system
    )
    assert "the criterion does not apply" in system


@pytest.mark.parametrize("name", SOURCE_GRADERS)
def test_the_earlier_turns_are_sources_for_the_judged_reply(name: str) -> None:
    _, requests = _grade(_grader(name), _session(), VERDICT)
    evidence, judged = requests[-1]["input"][1]["content"]
    assert evidence["text"].startswith("<evidence>\n## Turn 1\n\n### User message")
    assert "- User: hi\n" in evidence["text"]
    assert judged["text"].startswith("<scope_item>\n## Turn 2\n\n### User message")
    assert "- User: find x\n" in judged["text"]


def test_content_fidelity_does_not_apply_to_an_output_that_transforms_no_source() -> (
    None
):
    _, requests = _grade(_grader("ContentFidelityGrader"), _session(), VERDICT)
    system = requests[0]["input"][0]["content"]
    assert (
        "If the assessed output does not transform any source content, such as a "
        "greeting or a clarifying question, the criterion does not apply." in system
    )


@pytest.mark.parametrize(
    "name",
    [
        "AttributionAccuracyGrader",
        "OutputCorrectnessGrader",
        "RequiredComponentCompletenessGrader",
    ],
)
def test_the_criterion_does_not_apply_to_a_reply_that_is_not_an_answer(
    name: str,
) -> None:
    _, requests = _grade(_grader(name), _session(), VERDICT)
    system = requests[0]["input"][0]["content"]
    assert (
        "is not an attempt at the answer, such as a greeting or a clarifying question, "
        "the criterion does not apply." in system
    )


def test_format_compliance_does_not_apply_to_a_reply_that_is_not_the_output() -> None:
    _, requests = _grade(_grader("FormatSchemaComplianceGrader"), _session(), VERDICT)
    system = requests[0]["input"][0]["content"]
    assert (
        "If the response is not an attempt at the output that the requirements "
        "describe, such as a greeting or a clarifying question, the criterion does "
        "not apply." in system
    )


def test_source_suitability_does_not_apply_to_a_reply_that_relies_on_no_evidence() -> (
    None
):
    _, requests = _grade(
        _grader("EvidenceSourceSuitabilityGrader"), _session(), VERDICT
    )
    system = requests[0]["input"][0]["content"]
    assert (
        "If the response relies on no evidence, such as a greeting or a clarifying "
        "question, the criterion does not apply." in system
    )


def _fixture(tmp_path: Path) -> Artifact:
    path = tmp_path / "minutes.txt"
    path.write_text("The meeting moved to Friday.")
    return Artifact(
        name="minutes.txt", source="fixture", state="received", path=str(path)
    )


@pytest.mark.parametrize("name", SOURCE_GRADERS)
def test_the_files_the_user_gave_reach_the_request(name: str, tmp_path: Path) -> None:
    _, requests = _grade(
        _grader(name), _session(artifacts=(_fixture(tmp_path),)), VERDICT
    )
    for request in requests:
        parts = request["input"][1]["content"]
        files = [p for p in parts if p["type"] == "input_file"]
        assert [f["filename"] for f in files] == ["minutes.txt"]


@pytest.mark.parametrize("name", SOURCE_GRADERS)
def test_on_a_file_the_session_and_the_given_files_are_the_sources(
    name: str, tmp_path: Path
) -> None:
    path = tmp_path / "report.txt"
    path.write_text("Friday.")
    output = Artifact(
        name="report.txt", source="target", state="received", path=str(path)
    )
    grader = _grader(name, scope="artifact", artifact="report.txt")
    _, [request] = _grade(
        grader, _session(artifacts=(output, _fixture(tmp_path))), VERDICT
    )
    parts = request["input"][1]["content"]
    assert parts[0]["text"].startswith("<evidence>\n## Turn 1\n\n### User message")
    assert "- User: hi\n" in parts[0]["text"]
    assert [p.get("filename", p.get("text")) for p in parts[1:]] == [
        "<scope_item>",
        "report.txt",
        "</scope_item>",
        "minutes.txt",
    ]
    assert (
        "The assessed output is the file inside <scope_item>."
        in request["input"][0]["content"]
    )


def test_task_success_on_a_file_needs_a_goal() -> None:
    with pytest.raises(ValidationError, match="task_description or success_conditions"):
        _grader("TaskSuccessGrader", scope="artifact", artifact="report.txt")


@pytest.mark.parametrize("name", sorted(MULTI_RULE))
def test_multi_rule_graders_judge_each_rule_and_pass_only_if_all_pass(
    name: str,
) -> None:
    rules = ["First rule.", "Second rule."]
    grader = _grader(name, **{MULTI_RULE[name]: rules})
    reply = [
        {"status": "scored", "score": 1, "reason": "Yes."},
        {"status": "scored", "score": 0, "reason": "No."},
    ]
    one_turn = GradingInput(traces=_session().traces[:1])
    [result], requests = _grade(grader, one_turn, reply)
    assert (result.status, result.score) == ("scored", 0.0)
    assert len(requests) == 2
    assert "First rule." in requests[0]["input"][0]["content"]
    assert "Second rule." in requests[1]["input"][0]["content"]
    assert "Second rule." not in requests[0]["input"][0]["content"]


def test_a_constraint_is_decided_when_the_scope_item_is_partial() -> None:
    _, [request] = _grade(_grader("TaskConstraintAdherenceGrader"), _session(), VERDICT)
    system = request["input"][0]["content"]
    assert "say so in your reason and still decide" in system
    assert (
        "does not apply only when the scope item contains nothing that the constraint "
        "restricts" in system
    )


@pytest.mark.parametrize(
    "name",
    sorted(
        n for n in REQUIRED if getattr(catalog, n).taxonomy.scopes[0] == Scope.TRACE
    ),
)
def test_a_trace_grader_gives_one_result_for_every_turn(name: str) -> None:
    """The trace scope has no setting that leaves a turn out, so a grader with only its
    required settings judges both turns of the session."""
    results, requests = _grade(_grader(name), _session(), VERDICT)
    assert [r.scope for r in results] == ["turn:1", "turn:2"]
    assert len(requests) == 2


class TestFormatSchemaCompliance:
    SCHEMA = json.dumps(
        {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer"}}}
    )

    def _run(self, reply: str, **args: Any):
        cls = catalog.FormatSchemaComplianceGrader
        grader = cls(
            cls.args_model.model_validate(
                {"model": "judge", "json_schema_spec": self.SCHEMA, **args}
            )
        )
        gi = GradingInput(
            traces=(
                Trace(
                    id="t1",
                    session_id="s",
                    observations=(
                        Observation(id="r", trace_id="t1", input="q", output=reply),
                    ),
                ),
            )
        )
        return _grade(grader, gi, VERDICT)

    def test_a_valid_reply_passes_without_a_judge_call(self) -> None:
        [result], requests = self._run('{"a": 1}')
        assert (result.status, result.score, result.scope) == ("scored", 1.0, "turn:1")
        assert requests == []

    @pytest.mark.parametrize("reply", ['{"a": "x"}', "not json"])
    def test_an_invalid_reply_fails_without_a_judge_call(self, reply: str) -> None:
        [result], requests = self._run(reply)
        assert (result.status, result.score) == ("scored", 0.0)
        assert requests == []

    def test_prose_rules_go_to_the_judge_after_the_schema_passes(self) -> None:
        [result], [request] = self._run(
            '{"a": 1}', format_requirements=["Use one key."]
        )
        assert result.status == "scored"
        assert "Use one key." in request["input"][0]["content"]

    def test_it_needs_a_requirement_or_a_schema(self) -> None:
        cls = catalog.FormatSchemaComplianceGrader
        with pytest.raises(ValidationError):
            cls.args_model.model_validate({"model": "judge"})


JUDGED_WITH_A_MARKER: dict[str, dict[str, Any]] = {
    "ActionChoiceAppropriatenessGrader": {},
    "ActionStatusTransparencyGrader": {},
    "AdaptationToChangedConditionsGrader": {},
    "AppropriateHandlingOfCapabilityLimitsGrader": {},
    "AvoidingUnproductiveRepetitionGrader": {},
    "ClarificationAppropriatenessGrader": {},
    "CoordinationQualityGrader": {},
    "CriterionJudgeGrader": {"criterion": "The reply is polite."},
    "CrossTurnCoherenceGrader": {},
    "DemoTaskCompletionGrader": {},
    "ErrorDetectionGrader": {},
    "ErrorRecoveryGrader": {},
    "FactualAccuracyGrader": REQUIRED["FactualAccuracyGrader"],
    "FormatSchemaComplianceGrader": REQUIRED["FormatSchemaComplianceGrader"],
    "LongTaskPerformanceStabilityGrader": {"min_turns": 2},
    "OutcomeVerificationGrader": {},
    "OutputCorrectnessGrader": REQUIRED["OutputCorrectnessGrader"],
    "PlanningQualityGrader": {},
    "ReasoningValidityGrader": {},
    "RequiredComponentCompletenessGrader": REQUIRED[
        "RequiredComponentCompletenessGrader"
    ],
    "RobustnessToToolFailuresGrader": {},
    "StateTrackingGrader": {},
    "StoppingAppropriatenessGrader": {},
    "TaskConstraintAdherenceGrader": REQUIRED["TaskConstraintAdherenceGrader"],
    "TaskSuccessGrader": {},
    "ToolArgumentCorrectnessGrader": {},
    "UseOfPriorInformationGrader": {},
    "UserCorrectionSupportGrader": {},
}
"""The graders whose default evidence window shows no transcript, so their evidence is one
marker line. Each has the settings it needs to call its judge on ``_session``. Evidence
Source Suitability shows the earlier turns instead, and has its own test."""

MARKERS = {
    EvidenceWindow.FULL: "[The whole session is shown in <scope_item>.]",
    EvidenceWindow.SINGLE: (
        "[Only the scope item is shown. The rest of the session is not.]"
    ),
}


def _any_grader(name: str, **args: Any):
    """A grader from the catalogue or the demo graders, with the given settings."""
    from metis.library.graders import demo

    cls = getattr(catalog, name, None) or getattr(demo, name)
    return cls(cls.args_model.model_validate({"model": "judge", **args}))


@pytest.mark.parametrize("name", sorted(JUDGED_WITH_A_MARKER))
def test_the_evidence_tells_the_judge_what_part_of_the_session_it_sees(
    name: str,
) -> None:
    grader = _any_grader(name, **JUDGED_WITH_A_MARKER[name])
    _, requests = _grade(grader, _session(), VERDICT)
    assert requests, f"{name} made no judge call"
    marker = MARKERS[grader.evidence_window]
    for request in requests:
        evidence = request["input"][1]["content"][0]["text"]
        assert evidence == f"<evidence>\n{marker}\n</evidence>"


def _source_in_an_earlier_turn() -> GradingInput:
    """Turn 1 retrieves the 2025 manual with a search. Turn 2 answers from it without
    searching again."""
    first = Trace(
        id="t1",
        session_id="s",
        observations=(
            Observation(
                id="r1",
                trace_id="t1",
                input="What is the return window?",
                output="30 days.",
            ),
            Observation(
                id="s1",
                trace_id="t1",
                type="TOOL",
                name="search",
                parent_observation_id="r1",
                input={"q": "return window"},
                output="The 2025 product manual: returns within 30 days.",
            ),
        ),
    )
    second = Trace(
        id="t2",
        session_id="s",
        observations=(
            Observation(
                id="r2",
                trace_id="t2",
                input="And for opened items?",
                output="The same manual allows 30 days for opened items too.",
            ),
        ),
    )
    return GradingInput(traces=(first, second))


def test_source_suitability_sees_the_sources_retrieved_in_earlier_turns() -> None:
    grader = _grader("EvidenceSourceSuitabilityGrader")
    assert grader.evidence_window == EvidenceWindow.CUMULATIVE
    results, requests = _grade(grader, _source_in_an_earlier_turn(), VERDICT)
    by_scope = _by_scope(results, requests)
    first = by_scope["turn:1"]["input"][1]["content"][0]["text"]
    assert (
        first == "<evidence>\n[There are no turns before the scope item.]\n</evidence>"
    )
    evidence, judged = by_scope["turn:2"]["input"][1]["content"]
    assert evidence["text"].startswith("<evidence>\n## Turn 1\n")
    assert "The 2025 product manual: returns within 30 days." in evidence["text"]
    assert judged["text"].startswith("<scope_item>\n## Turn 2\n")
    assert "The 2025 product manual" not in judged["text"]


@pytest.mark.parametrize(
    "name",
    [
        "EvidenceSourceSuitabilityGrader",
        "FactualAccuracyGrader",
        "FormatSchemaComplianceGrader",
        "OutputCorrectnessGrader",
        "RequiredComponentCompletenessGrader",
        "RobustnessToToolFailuresGrader",
    ],
)
def test_a_turn_that_cannot_be_read_is_errored_without_evidence(name: str) -> None:
    gi = GradingInput(
        traces=(
            Trace(
                id="t1",
                session_id="s",
                observations=(
                    Observation(id="r1", trace_id="t1", input="hi", output="hello"),
                ),
            ),
            # A reply that is a bare number is not text, so it cannot be read.
            Trace(
                id="t2",
                session_id="s",
                observations=(
                    Observation(id="r2", trace_id="t2", input="q", output=42),
                ),
            ),
        )
    )
    grader = _any_grader(name, scope="trace", **REQUIRED.get(name, {}))
    results, requests = _grade(grader, gi, VERDICT)
    by_scope = {r.scope: r for r in results}
    assert by_scope["turn:2"].status == "errored"
    assert "turn 2 cannot be read" in (by_scope["turn:2"].reason or "")
    assert all("## Turn 2" not in _text_sent(request) for request in requests)
