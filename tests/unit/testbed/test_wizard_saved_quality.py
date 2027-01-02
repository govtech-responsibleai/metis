"""The Specification quality of a saved run, computed again."""

from __future__ import annotations

import hashlib
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml
from typer.testing import CliRunner

from metis.testbed.wizard.calculation import calculate_scores
from metis.testbed.wizard.cli import app
from metis.testbed.wizard.contracts import (
    EvaluationRequest,
    SavedRunQuality,
    SelectedTestCaseJudge,
    WizardState,
)
from metis.testbed.wizard.embeddings import read_specification
from metis.testbed.wizard.evaluation import OneShotInteraction, run_evaluation
from metis.testbed.wizard.matching_benchmark import JUDGE_CALLS, CallUsage
from metis.testbed.wizard.saved_quality import QUALITY_FILE, compute_saved_quality
from metis.testbed.wizard.specification_quality import NO_JUDGE
from metis.testbed.wizard.test_case_judge.benchmark import (
    QUESTIONS,
    JudgeCall,
    Request,
)
from metis.testbed.wizard.test_case_judge.verdicts import judge_qualities

if TYPE_CHECKING:
    from metis.testbed.wizard.contracts import ReasoningEffort

REFERENCE = (
    Path(__file__).resolve().parents[3]
    / "packages/testbed/wizard/cases/billing-support/outputs/reference/specification.yaml"
)
JUDGE = SelectedTestCaseJudge(
    method="judge.gemini-4-neon",
    prompt="few-shot",
    model="gemini-4-neon",
    effort="medium",
    instructions="Judge the pair.",
    calls=1,
    queue="test-case-judge",
    annotator="annotator",
    labelled_pairs=10,
    agreement=0.9,
    kappa=0.8,
    selected_at=datetime(2026, 12, 1, tzinfo=UTC),
)
NOW = datetime(2026, 12, 31, tzinfo=UTC)


class LocalEmbedder:
    model = "local-embedding"
    endpoint_hash = "test-endpoint"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed(self, text: str) -> list[float]:
        self.calls.append(text)
        return [
            float(value + 1) for value in hashlib.sha256(text.encode()).digest()[:8]
        ]


class AcceptingJudge:
    """Say yes to every question about every pair."""

    model = "gemini-4-neon"
    calls = JUDGE_CALLS
    effort: ReasoningEffort = "medium"

    def __init__(self) -> None:
        self.asked: list[Request] = []

    def answer(self, request: Request) -> JudgeCall:
        self.asked.append(request)
        answers = {question.id: True for question in QUESTIONS}
        return JudgeCall(
            answers=answers,
            reasons=dict.fromkeys(answers, "Given."),
            usage=CallUsage(seconds=1.0),
        )


class ReferenceTarget:
    """Give the reference of the case as the generated Specification."""

    name = "test-target"

    def __init__(self) -> None:
        self._specification = read_specification(REFERENCE)

    def start(self, evidence: object) -> WizardState:
        return WizardState(
            raw=None,
            specification=self._specification,
            outcome="awaiting_response",
            stage="clarify",
            pending={"type": "chat"},
        )

    def respond(self, state: WizardState, response: object) -> WizardState:
        raise AssertionError("No response is needed")

    def end(self, state: WizardState) -> WizardState:
        return WizardState(
            raw=None, specification=self._specification, outcome="done", stage="done"
        )


@pytest.fixture
def embedder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LocalEmbedder:
    provider = LocalEmbedder()
    monkeypatch.setattr(
        "metis.testbed.wizard.embeddings.GatewayEmbedder", lambda: provider
    )
    monkeypatch.setattr(
        "metis.testbed.wizard.calculation.RESULTS_ROOT", tmp_path / "results"
    )
    return provider


@pytest.fixture
def saved_run(tmp_path: Path, embedder: LocalEmbedder) -> Path:
    """A run saved without a Test Case judge."""
    case = tmp_path / "cases/billing-support"
    (case / "inputs/full").mkdir(parents=True)
    (case / "outputs/reference").mkdir(parents=True)
    (case / "inputs/full/prompt.md").write_text("Billing support product")
    shutil.copyfile(REFERENCE, case / "outputs/reference/specification.yaml")
    config = tmp_path / "cases/config.yaml"
    config.write_text(
        yaml.safe_dump(
            {"id": "test", "version": 1, "component": "wizard", "cases": [case.name]}
        )
    )
    _, output = run_evaluation(
        EvaluationRequest(
            config_path=config, results_root=tmp_path / "results", target_version="v1"
        ),
        target=ReferenceTarget(),
        interaction=OneShotInteraction(),
    )
    return output


def test_a_saved_run_gets_its_specification_quality_again(
    saved_run: Path, embedder: LocalEmbedder, tmp_path: Path
) -> None:
    run_record = (saved_run / "run.json").read_bytes()
    embedder.calls.clear()
    first, again = AcceptingJudge(), AcceptingJudge()

    def compute(model: AcceptingJudge) -> tuple[SavedRunQuality, list[str]]:
        return compute_saved_quality(
            saved_run,
            judge=JUDGE,
            cache_dir=tmp_path / "answers",
            env={},
            now=NOW,
            sources=lambda method, env: model,
        )

    compute(first)
    saved, left_out = compute(again)

    assert left_out == []
    assert (
        SavedRunQuality.model_validate_json((saved_run / QUALITY_FILE).read_text())
        == saved
    )
    assert saved.test_case_judge == JUDGE
    [case] = saved.cases
    for quality in (case.quality, case.reference_quality):
        assert quality.groundedness is not None
        assert quality.groundedness.value == 1.0
        assert quality.value is not None
    assert embedder.calls == []
    assert first.asked
    assert again.asked == []
    assert (saved_run / "run.json").read_bytes() == run_record


def test_the_quality_command_says_why_without_a_judge(
    saved_run: Path, tmp_path: Path
) -> None:
    result = CliRunner().invoke(
        app,
        [
            "eval",
            "quality",
            str(saved_run),
            "--test-case-judge",
            str(tmp_path / "no-judge.json"),
        ],
    )

    assert result.exit_code == 0, result.output
    saved = SavedRunQuality.model_validate_json((saved_run / QUALITY_FILE).read_text())
    assert saved.test_case_judge is None
    assert saved.cases[0].quality.not_computed["groundedness"] == NO_JUDGE
    assert "Saved:" in result.output


def test_scoring_one_specification_uses_the_judge_when_it_is_given(
    tmp_path: Path, embedder: LocalEmbedder
) -> None:
    path = tmp_path / "scored/specification.yaml"
    reference = tmp_path / "reference/specification.yaml"
    for copy in (path, reference):
        copy.parent.mkdir()
        shutil.copyfile(REFERENCE, copy)
    model = AcceptingJudge()

    def judge(qualities):
        return judge_qualities(
            qualities, JUDGE, tmp_path / "answers", {}, lambda method, env: model
        )

    result = calculate_scores(path, reference=reference, judge=judge)

    assert result.quality is not None
    assert result.reference_quality is not None
    for quality in (result.quality, result.reference_quality):
        assert quality.groundedness is not None
        assert quality.groundedness.value == 1.0
