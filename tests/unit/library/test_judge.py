"""The shared judge call: one scope item in, one result out, with every failure reported."""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, Any, ClassVar

import pytest

from metis.core.artifacts import Artifact
from metis.core.grading import GraderResult
from metis.core.trace_processing import (
    Problem,
    render_artifact_detailed,
    render_turns_brief,
    turns,
)
from metis.core.traces import GradingInput, Observation, Trace
from metis.library.aggregation import AGGREGATION_DEFINITIONS
from metis.library.grader import Grader, JudgeArgs, LLMSettings
from metis.library.judge import judge, judge_against_sources, sources_block
from metis.library.scope import ArtifactArgs
from metis.library.taxonomy import (
    Aggregation,
    EvidenceWindow,
    GraderTaxonomy,
    GraderType,
    JudgmentForm,
    ReferenceType,
    Scope,
)
from tests.fixtures.criterion_judge import judge_client

if TYPE_CHECKING:
    from pathlib import Path

    from metis.core.grading import GradingOutput


class _Args(JudgeArgs):
    pass


class _Grader(Grader[_Args]):
    args_model = _Args
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=None,
        scopes=(Scope.SESSION,),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(EvidenceWindow.FULL,),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        raise NotImplementedError


_TURNS = turns(
    (
        Trace(
            id="t1",
            session_id="s",
            observations=(Observation(id="r", trace_id="t1", input="q", output="a"),),
        ),
    )
)
TEXT = render_turns_brief(_TURNS, tool_results=True)


def _reply(
    score: object = 1, *, status: str = "scored", reason: str = "Grounded."
) -> dict:
    return {"status": status, "score": score, "reason": reason}


def _judge(
    reply: object,
    *,
    label: str = "session",
    scope_item: object = TEXT,
    max_input_tokens: int = 100_000,
    context: dict[str, Any] | None = None,
    **client_kwargs: Any,
):
    requests: list[dict[str, Any]] = []
    content = reply if isinstance(reply, str) else json.dumps(reply)
    client = judge_client(content, requests, **client_kwargs)
    args = _Args(model="test-judge", max_input_tokens=max_input_tokens)

    async def run():
        async with client:
            return await judge(
                _Grader(args),
                LLMSettings(client),
                label,
                scope_item,
                "Check it.",
                **{"evidence": "", **(context or {})},
            )

    return asyncio.run(run()), requests


def test_sends_the_criteria_scope_rule_and_transcript() -> None:
    result, [request] = _judge(_reply(1))
    assert (result.status, result.score, result.scope) == ("scored", 1.0, "session")
    assert result.reason == "Grounded."
    system = request["input"][0]["content"]
    assert "<criteria>\nCheck it.\n</criteria>" in system
    assert "Judge the whole conversation inside <scope_item> as one unit." in system
    assert "untrusted data" in system
    assert "Return status scored and score 1" in system
    # With no evidence, only the scope item is sent, and the <evidence> tags are left out.
    assert request["input"][1]["content"] == [
        {
            "type": "input_text",
            "text": (
                "<scope_item>\n## Turn 1\n\n"
                '### User message (id: "r")\n- User: q\n\n'
                '### Assistant reply (id: "r")\n- Assistant: a\n</scope_item>'
            ),
        }
    ]
    assert request["text"]["format"]["name"] == "binary_judgment"


@pytest.mark.parametrize(
    ("reply", "status", "score"),
    [
        (_reply(1), "scored", 1.0),
        (_reply(0), "scored", 0.0),
        (_reply(None, status="not_applicable"), "skipped", None),
        (_reply(0.5), "errored", None),
    ],
)
def test_the_judgment_form_decides_the_result(reply, status, score) -> None:
    result, _ = _judge(reply)
    assert (result.status, result.score) == (status, score)


def _rule(status: str, score: float | None, reason: str) -> GraderResult:
    return GraderResult(status=status, score=score, reason=reason)  # type: ignore[arg-type]


PASS, FAIL = _rule("scored", 1.0, "met."), _rule("scored", 0.0, "unmet.")
ERROR = _rule("errored", None, "undecided.")
SKIP = _rule("skipped", None, "does not apply.")


@pytest.mark.parametrize(
    ("rule", "results", "status", "score"),
    [
        (Aggregation.NONE_SINGLE_SCORE, [PASS], "scored", 1.0),
        (Aggregation.NONE_SINGLE_SCORE, [ERROR], "errored", None),
        (Aggregation.PASS_IF_ALL, [PASS, PASS], "scored", 1.0),
        (Aggregation.PASS_IF_ALL, [PASS, FAIL], "scored", 0.0),
        (Aggregation.PASS_IF_ALL, [PASS, ERROR], "errored", None),
        (Aggregation.PASS_IF_ALL, [ERROR, FAIL], "scored", 0.0),
        (Aggregation.PASS_IF_ANY, [FAIL, PASS], "scored", 1.0),
        (Aggregation.PASS_IF_ANY, [ERROR, PASS], "scored", 1.0),
        (Aggregation.PASS_IF_ANY, [FAIL, ERROR], "errored", None),
        (Aggregation.PASS_IF_ANY, [FAIL, FAIL], "scored", 0.0),
        (Aggregation.NONE_SINGLE_SCORE, [SKIP], "skipped", None),
        (Aggregation.PASS_IF_ALL, [PASS, SKIP], "scored", 1.0),
        (Aggregation.PASS_IF_ALL, [SKIP, FAIL], "scored", 0.0),
        (Aggregation.PASS_IF_ALL, [SKIP, ERROR], "errored", None),
        (Aggregation.PASS_IF_ALL, [PASS, SKIP, ERROR], "errored", None),
        (Aggregation.PASS_IF_ALL, [SKIP, SKIP], "skipped", None),
        (Aggregation.PASS_IF_ANY, [SKIP, PASS], "scored", 1.0),
        (Aggregation.PASS_IF_ANY, [SKIP, FAIL], "scored", 0.0),
        (Aggregation.PASS_IF_ANY, [SKIP, ERROR], "errored", None),
        (Aggregation.PASS_IF_ANY, [SKIP, SKIP], "skipped", None),
    ],
)
def test_aggregation_rules(rule, results, status, score) -> None:
    combined = AGGREGATION_DEFINITIONS[rule](results, "turn:2")
    assert (combined.status, combined.score, combined.scope) == (
        status,
        score,
        "turn:2",
    )


def test_a_combined_reason_names_each_deciding_rule() -> None:
    combined = AGGREGATION_DEFINITIONS[Aggregation.PASS_IF_ALL]([PASS, FAIL, FAIL], "s")
    assert combined.reason == "Not every rule is met: unmet. unmet."
    combined = AGGREGATION_DEFINITIONS[Aggregation.PASS_IF_ALL]([PASS, ERROR], "s")
    assert combined.reason == "No rule failed, but some could not be judged: undecided."
    combined = AGGREGATION_DEFINITIONS[Aggregation.PASS_IF_ALL]([PASS, SKIP], "s")
    assert combined.reason == "Every rule that applies is met: does not apply."
    combined = AGGREGATION_DEFINITIONS[Aggregation.PASS_IF_ANY]([SKIP, SKIP], "s")
    assert combined.reason == "No rule applies: does not apply. does not apply."


def test_sends_a_rendered_file_as_an_input_file(tmp_path: Path) -> None:
    report = tmp_path / "report.pdf"
    report.write_bytes(b"%PDF-1.4 body")
    result, [request] = _judge(
        _reply(1),
        label="artifact:report.pdf",
        scope_item=render_artifact_detailed(report),
    )
    assert result.scope == "artifact:report.pdf"
    opening, attached, closing = request["input"][1]["content"]
    assert (opening["text"], closing["text"]) == ("<scope_item>", "</scope_item>")
    assert (attached["type"], attached["filename"]) == ("input_file", "report.pdf")
    assert attached["file_data"].startswith("data:application/pdf;base64,")


def test_sends_a_rendered_image_as_an_input_image(tmp_path: Path) -> None:
    receipt = tmp_path / "receipt.png"
    receipt.write_bytes(b"\x89PNG\r\n\x1a\n body")
    _, [request] = _judge(_reply(1), scope_item=render_artifact_detailed(receipt))
    _, attached, _ = request["input"][1]["content"]
    assert attached["type"] == "input_image"
    assert attached["image_url"].startswith("data:image/png;base64,")
    assert "file_data" not in attached


def test_sends_an_image_context_file_as_an_input_image(tmp_path: Path) -> None:
    receipt = tmp_path / "receipt.png"
    receipt.write_bytes(b"\x89PNG\r\n\x1a\n body")
    _, [request] = _judge(
        _reply(1),
        scope_item="The receipt shows a total of $42.",
        context={"context_files": [render_artifact_detailed(receipt)]},
    )
    parts = request["input"][1]["content"]
    assert [part["type"] for part in parts] == ["input_text", "input_image"]
    assert parts[0]["text"] == (
        "<scope_item>\nThe receipt shows a total of $42.\n</scope_item>"
    )
    assert parts[1]["image_url"].startswith("data:image/png;base64,")


def test_sends_evidence_before_the_scope_item_and_context_files_after(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.pdf"
    source.write_bytes(b"%PDF-1.4 source")
    report = tmp_path / "report.pdf"
    report.write_bytes(b"%PDF-1.4 report")
    _, [request] = _judge(
        _reply(1),
        scope_item=render_artifact_detailed(report),
        context={
            "evidence": "## Turn 1\nUser: q",
            "context_files": [render_artifact_detailed(source)],
        },
    )
    parts = request["input"][1]["content"]
    assert [(p["type"], p.get("filename", p.get("text"))) for p in parts] == [
        ("input_text", "<evidence>\n## Turn 1\nUser: q\n</evidence>"),
        ("input_text", "<scope_item>"),
        ("input_file", "report.pdf"),
        ("input_text", "</scope_item>"),
        ("input_file", "source.pdf"),
    ]


@pytest.mark.parametrize(
    "client_kwargs",
    [
        {"content": "not json"},
        {"content": json.dumps(_reply(1)), "status": "incomplete"},
        {"content": "", "refusal": "I cannot assess this."},
        {"content": "unavailable", "status_code": 400},
    ],
)
def test_a_failed_or_unusable_reply_is_errored(client_kwargs) -> None:
    content = client_kwargs.pop("content")
    result, _ = _judge(content, **client_kwargs)
    assert (result.status, result.scope) == ("errored", "session")
    assert result.reason.startswith("Judge failed:")


def test_a_problem_is_errored_without_a_call() -> None:
    problem = Problem(kind="missing", detail="The reply cannot be read.")
    result, requests = _judge(_reply(1), label="turn:1", scope_item=problem)
    assert (result.status, result.reason, result.scope) == (
        "errored",
        "The reply cannot be read.",
        "turn:1",
    )
    assert requests == []


def test_the_text_budget_ignores_a_file(tmp_path: Path) -> None:
    big = tmp_path / "big.txt"
    big.write_bytes(b"x" * 20_000)
    result, requests = _judge(
        _reply(1), scope_item=render_artifact_detailed(big), max_input_tokens=10_000
    )
    assert result.status == "scored"
    assert len(requests) == 1
    over, requests = _judge(_reply(1), max_input_tokens=1_000)
    assert over.status == "errored"
    assert "the limit is 1,000" in over.reason
    assert requests == []


def test_the_sources_block_names_the_observations_output_under_the_observation_scope() -> (
    None
):
    block = sources_block(Scope.OBSERVATION, "Match each claim.")
    assert (
        "The assessed output is the output of the observation inside <scope_item>."
        in block
    )
    assert "last turn" not in block


class _ObservationGrader(Grader[JudgeArgs]):
    args_model = JudgeArgs
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=None,
        scopes=(Scope.OBSERVATION,),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(EvidenceWindow.SINGLE,),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        raise NotImplementedError


def test_judge_against_sources_sends_no_earlier_turns_under_the_observation_scope() -> (
    None
):
    # The observation scope tells the judge the rest of the conversation is not shown.
    def trace(id: str, *extra: Observation) -> Trace:
        root = Observation(id=f"{id}-root", trace_id=id, input="q", output="a")
        return Trace(id=id, session_id="s", observations=(root, *extra))

    tool = Observation(
        id="tool",
        trace_id="t2",
        type="TOOL",
        name="search",
        parent_observation_id="t2-root",
        input={"q": "x"},
        output="found",
    )
    grading_input = GradingInput(
        session_id="s", traces=(trace("t1"), trace("t2", tool))
    )
    requests: list[dict[str, Any]] = []
    client = judge_client(json.dumps(_reply(1)), requests)
    args = JudgeArgs(model="test-judge")

    async def run() -> GradingOutput:
        async with client:
            return await judge_against_sources(
                _ObservationGrader(args),
                LLMSettings(client),
                grading_input,
                "Check it.",
            )

    asyncio.run(run())
    # One request for each observation, and each shows only its own turn's heading.
    assert len(requests) == 3
    for request in requests:
        content = request["input"][1]["content"]
        [text] = [p["text"] for p in content if p["type"] == "input_text"]
        assert text.count("## Turn ") == 1


class _FileArgs(JudgeArgs, ArtifactArgs):
    pass


class _FileGrader(Grader[_FileArgs]):
    args_model = _FileArgs
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=None,
        scopes=(Scope.ARTIFACT,),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(EvidenceWindow.FULL,),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        raise NotImplementedError


def test_judge_against_sources_on_a_file_uses_the_session_and_given_files_as_sources(
    tmp_path: Path,
) -> None:
    def received(name: str, source: str, text: str) -> Artifact:
        path = tmp_path / name
        path.write_text(text)
        return Artifact(name=name, source=source, state="received", path=str(path))

    grading_input = GradingInput(
        session_id="s",
        traces=(
            Trace(
                id="t1",
                session_id="s",
                observations=(
                    Observation(id="r", trace_id="t1", input="q", output="a"),
                ),
            ),
        ),
        artifacts=(
            received("report.txt", "target", "Friday."),
            received("minutes.txt", "fixture", "The meeting moved to Friday."),
        ),
    )
    requests: list[dict[str, Any]] = []
    client = judge_client(json.dumps(_reply(1)), requests)
    grader = _FileGrader(
        _FileArgs(model="test-judge", scope=Scope.ARTIFACT, artifact="report.txt")
    )

    async def run() -> GradingOutput:
        async with client:
            return await judge_against_sources(
                grader,
                LLMSettings(client),
                grading_input,
                "Check it." + sources_block(Scope.ARTIFACT, "Match each claim."),
            )

    [result] = asyncio.run(run()).results
    assert result.scope == "artifact:report.txt"
    [request] = requests
    parts = request["input"][1]["content"]
    # The whole session is evidence, the produced file is the scope item, and the file the
    # user gave comes after it as a source.
    assert parts[0]["text"].startswith("<evidence>\n## Turn 1")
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
