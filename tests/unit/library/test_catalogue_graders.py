"""The Execution and Decision Quality and Task and Output Quality graders, with a mocked judge.

The shared steps (evidence items, prompt layout, judgment form, aggregation) are tested in
``test_judge.py`` and ``tests/unit/core``. These tests check what each grader owns: its required
settings, the text its settings put in the prompt, its evidence checks, and the scope of its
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
from metis.library.taxonomy import Scope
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
    "SpeechRecognitionAccuracyGrader": {
        "reference_transcript": "Book a table for two."
    },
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
def test_the_default_judges_one_item_and_names_it(name: str, tmp_path: Path) -> None:
    extra_args: dict[str, Any] = {}
    gi = _session()
    default_scope = getattr(catalog, name).taxonomy.scopes[0]
    if default_scope == Scope.ARTIFACT:
        report = tmp_path / "report.txt"
        report.write_text("- one\n- two")
        gi = _session(
            artifacts=(
                Artifact(
                    name="report.txt",
                    source="target",
                    state="received",
                    path=str(report),
                    at_simulated_turn=1,
                ),
            )
        )
        extra_args["artifact"] = "report.txt"
    grader = _grader(name, **extra_args, **ARTIFACT_GOAL.get(name, {}))
    results, requests = _grade(grader, gi, VERDICT)
    if default_scope == Scope.OBSERVATION:
        assert len(results) >= 1
        assert all(r.status == "scored" for r in results), [r.reason for r in results]
        assert all("observation:" in (r.scope or "") for r in results)
    else:
        [result] = results
        assert result.status == "scored", result.reason
        assert result.score == 1.0
        if default_scope == Scope.TRACE:
            expected_scope = "turn:2"
        elif default_scope == Scope.ARTIFACT:
            expected_scope = "artifact:report.txt"
        else:
            expected_scope = "session"
        assert result.scope == expected_scope
    request = requests[0]
    system = request["input"][0]["content"]
    assert "untrusted evidence" in system
    for value in REQUIRED[name].values():
        for text in value if isinstance(value, list) else [value]:
            assert text in system, f"{name} leaves {text!r} out of the prompt"


@pytest.mark.parametrize("name", sorted(REQUIRED))
def test_an_empty_session_is_errored_without_a_judge_call(name: str) -> None:
    [result], requests = _grade(
        _grader(name, **({"available_tools": ["t"]} if name in TOOL_GRADERS else {})),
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
def test_a_task_description_is_optional_and_reaches_the_prompt(
    name: str, tmp_path: Path
) -> None:
    cls = getattr(catalog, name)
    extra: dict[str, Any] = {}
    gi = _session()
    if cls.taxonomy.scopes[0] == Scope.ARTIFACT:
        path = tmp_path / "report.txt"
        path.write_text("done")
        gi = _session(
            artifacts=(
                Artifact(
                    name="report.txt",
                    source="target",
                    state="received",
                    path=str(path),
                ),
            )
        )
        extra["artifact"] = "report.txt"
    _, requests = _grade(_grader(name, **extra), gi, VERDICT)
    system = requests[0]["input"][0]["content"]
    if cls.taxonomy.scopes[0] == Scope.ARTIFACT:
        assert "No task description is given" in system
    else:
        assert "Infer what the user asked for" in system
    _, requests = _grade(
        _grader(name, task_description="Book a flight to Osaka.", **extra),
        gi,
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
            if name in TOOL_GRADERS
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


def _evidence(request: dict) -> str:
    """The evidence text the judge was sent."""
    return "\n".join(part["text"] for part in request["input"][1]["content"])


def _by_scope(
    results: list[GraderResult], requests: list[dict]
) -> dict[str | None, dict]:
    """Each judge request, keyed by the scope label of its result."""
    return {r.scope: request for r, request in zip(results, requests, strict=True)}


def test_tool_choice_judges_each_observation_on_its_own() -> None:
    results, requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _session(), VERDICT
    )
    assert [r.scope for r in results] == [
        "turn:1/observation:r1",
        "turn:2/observation:r2",
        "turn:2/observation:a2",
        "turn:2/observation:g2",
        "turn:2/observation:tool",
    ]
    assert all(r.status == "scored" for r in results), [r.reason for r in results]
    evidence = {
        scope: _evidence(r) for scope, r in _by_scope(results, requests).items()
    }
    assert "Tools offered to planner: search\n" in evidence["turn:2/observation:g2"]
    assert "Tools offered" not in evidence["turn:2/observation:tool"]


def test_tool_choice_judges_a_model_call_that_chose_no_tool() -> None:
    results, requests = _grade(
        _grader(
            "ToolChoiceAppropriatenessGrader", available_tools=["search: Searches"]
        ),
        _answer_without_tools(),
        VERDICT,
    )
    assert [(r.status, r.score) for r in results] == [("scored", 1.0)] * 2
    request = _by_scope(results, requests)["turn:1/observation:g1"]
    assert "Tools offered: search\n" in _evidence(request)
    assert "search: Searches" in request["input"][0]["content"]


def test_tool_choice_judges_a_session_with_no_tool_calls() -> None:
    [result], [request] = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _no_tool_calls(), VERDICT
    )
    assert (result.scope, result.status) == ("turn:1/observation:r1", "scored")
    assert "Tools offered" not in _evidence(request)


def test_the_observation_type_narrows_tool_choice_to_model_calls() -> None:
    results, _ = _grade(
        _grader("ToolChoiceAppropriatenessGrader", observation_type="GENERATION"),
        _session(),
        VERDICT,
    )
    assert [r.scope for r in results] == ["turn:2/observation:g2"]


def test_on_turn_3_the_judge_sees_a_menu_without_route_analysis() -> None:
    """The toyapp's coordinator is offered ``route_analysis`` only on turn 2, so the judge
    of turn 3's ``clarify`` must not be told that it could have routed to analysis."""
    results, requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader"),
        GradingInput(traces=toyapp_session()),
        VERDICT,
    )
    turn_3 = _by_scope(results, requests)["turn:3/observation:t3-coordinator"]
    evidence = _evidence(turn_3)
    assert "Tools offered to agent-turn: answer, clarify, route_rag\n" in evidence
    assert "route_analysis" not in evidence
    assert "route_analysis" not in turn_3["input"][0]["content"]


@pytest.mark.parametrize("name", sorted(TOOL_GRADERS))
def test_without_the_setting_the_judge_reads_each_calls_menu(name: str) -> None:
    _, requests = _grade(_grader(name), GradingInput(traces=toyapp_session()), VERDICT)
    system = requests[0]["input"][0]["content"]
    assert "<available_tools>" not in system
    assert '"Tools offered to' in system
    assert "the menu of the model call that made it" in system
    assert "complete set" not in system


def test_tool_choice_judges_a_model_call_whose_menu_is_not_recorded() -> None:
    results, requests = _grade(
        _grader("ToolChoiceAppropriatenessGrader"), _choices_only(), VERDICT
    )
    assert all(r.status == "scored" for r in results), [r.reason for r in results]
    request = _by_scope(results, requests)["turn:1/observation:g1"]
    assert "Tools offered: not recorded\n" in _evidence(request)
    assert (
        "system prompt and messages in the call's input"
        in (request["input"][0]["content"])
    )


@pytest.mark.parametrize("name", sorted(TOOL_GRADERS))
def test_the_tool_list_setting_reaches_the_prompt_beside_the_menus(name: str) -> None:
    grader = _grader(name, available_tools=["search(query): Searches the index"])
    _, requests = _grade(grader, _session(), VERDICT)
    system = requests[0]["input"][0]["content"]
    assert "<available_tools>\n1. search(query): Searches the index\n" in system
    assert "the person who set up this grader" in system
    assert '"Tools offered to' in system
    assert "complete set" not in system


def test_coordination_skips_without_delegation() -> None:
    [result], requests = _grade(
        _grader("CoordinationQualityGrader"), _session(agent=None), VERDICT
    )
    assert result.status == "skipped"
    assert "delegation" in result.reason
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
    [result], requests = _grade(
        _grader("CoordinationQualityGrader"),
        GradingInput(traces=(trace,)),
        VERDICT,
    )
    assert result.status == "skipped"
    assert "delegation" in result.reason
    assert requests == []


def test_session_graders_see_tool_results() -> None:
    _, [request] = _grade(_grader("ErrorRecoveryGrader"), _session(), VERDICT)
    [evidence] = request["input"][1]["content"]
    assert 'Tool result [ok]: {"hits": 1}' in evidence["text"]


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


SOURCE_GRADERS = sorted(
    [
        "AttributionAccuracyGrader",
        "ClaimSupportByEvidenceGrader",
        "ContentFidelityGrader",
    ]
)


@pytest.mark.parametrize("name", SOURCE_GRADERS)
def test_the_prompt_names_the_session_as_the_source(name: str) -> None:
    _, [request] = _grade(_grader(name), _session(), VERDICT)
    system = request["input"][0]["content"]
    assert (
        "the content that the user gave the agent or that the agent retrieved" in system
    )
    assert "the criterion does not apply" in system


@pytest.mark.parametrize("name", SOURCE_GRADERS)
def test_the_earlier_turns_are_sources_for_the_judged_reply(name: str) -> None:
    _, [request] = _grade(_grader(name), _session(), VERDICT)
    context, judged = request["input"][1]["content"]
    assert context["text"].startswith("## Turn 1\nUser: hi")
    assert judged["text"].startswith("## Turn 2\nUser: find x")


def _fixture(tmp_path: Path) -> Artifact:
    path = tmp_path / "minutes.txt"
    path.write_text("The meeting moved to Friday.")
    return Artifact(
        name="minutes.txt", source="fixture", state="received", path=str(path)
    )


@pytest.mark.parametrize("name", SOURCE_GRADERS)
def test_the_files_the_user_gave_reach_the_request(name: str, tmp_path: Path) -> None:
    _, [request] = _grade(
        _grader(name), _session(artifacts=(_fixture(tmp_path),)), VERDICT
    )
    files = [p for p in request["input"][1]["content"] if p["type"] == "input_file"]
    assert [f["filename"] for f in files] == ["minutes.txt"]


@pytest.mark.parametrize(
    "name",
    sorted(
        n
        for n in SOURCE_GRADERS
        if Scope.ARTIFACT in getattr(catalog, n).taxonomy.scopes
    ),
)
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
    assert parts[0]["text"].startswith("## Turn 1\nUser: hi")
    assert [p.get("filename") for p in parts[1:]] == ["report.txt", "minutes.txt"]
    assert (
        "The first attached file is the assessed output."
        in request["input"][0]["content"]
    )


@pytest.mark.parametrize("name", sorted(MULTI_RULE))
def test_multi_rule_graders_judge_each_rule_and_pass_only_if_all_pass(
    name: str, tmp_path: Path
) -> None:
    cls = getattr(catalog, name)
    extra: dict[str, Any] = {}
    gi = _session()
    if cls.taxonomy.scopes[0] == Scope.ARTIFACT:
        path = tmp_path / "report.txt"
        path.write_text("done")
        gi = _session(
            artifacts=(
                Artifact(
                    name="report.txt",
                    source="target",
                    state="received",
                    path=str(path),
                ),
            )
        )
        extra["artifact"] = "report.txt"
    rules = ["First rule.", "Second rule."]
    grader = _grader(name, **{MULTI_RULE[name]: rules}, **extra)
    reply = [
        {"status": "scored", "score": 1, "reason": "Yes."},
        {"status": "scored", "score": 0, "reason": "No."},
    ]
    [result], requests = _grade(grader, gi, reply)
    assert (result.status, result.score) == ("scored", 0.0)
    assert len(requests) == 2
    assert "First rule." in requests[0]["input"][0]["content"]
    assert "Second rule." in requests[1]["input"][0]["content"]
    assert "Second rule." not in requests[0]["input"][0]["content"]


def test_a_constraint_is_decided_when_the_evidence_is_partial() -> None:
    _, [request] = _grade(_grader("TaskConstraintAdherenceGrader"), _session(), VERDICT)
    system = request["input"][0]["content"]
    assert "say so in your reason and still decide" in system
    assert (
        "does not apply only when the evidence contains nothing that the constraint "
        "restricts" in system
    )


@pytest.mark.parametrize(
    "name",
    sorted(
        n for n in REQUIRED if getattr(catalog, n).taxonomy.scopes[0] == Scope.TRACE
    ),
)
def test_trace_graders_can_judge_every_turn(name: str) -> None:
    results, requests = _grade(_grader(name, turn="each"), _session(), VERDICT)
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
