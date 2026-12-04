"""GraderResult / GradingOutput (what a grader returns) and RecordedResult (what is stored)."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from metis.core.grading import GraderResult, GradingOutput, RecordedResult


class TestGraderResult:
    @pytest.mark.parametrize("score", [0.0, 0.5, 1.0])
    def test_scored_accepts_scores_in_range(self, score: float) -> None:
        assert GraderResult(status="scored", score=score, reason="r").score == score

    @pytest.mark.parametrize("score", [-0.01, 1.01, math.nan])
    def test_scored_rejects_out_of_range_or_nan(self, score: float) -> None:
        with pytest.raises(ValidationError):
            GraderResult(status="scored", score=score, reason="r")

    def test_scored_requires_a_score(self) -> None:
        with pytest.raises(ValidationError, match="score"):
            GraderResult(status="scored", reason="r")

    @pytest.mark.parametrize("status", ["skipped", "errored"])
    def test_unscored_statuses_reject_a_score(self, status: str) -> None:
        with pytest.raises(ValidationError, match="score"):
            GraderResult(status=status, score=0.0, reason="r")  # type: ignore[arg-type]

    @pytest.mark.parametrize("status", ["skipped", "errored"])
    def test_unscored_statuses_default_score_to_none(self, status: str) -> None:
        assert GraderResult(status=status, reason="r").score is None  # type: ignore[arg-type]

    def test_reason_is_required(self) -> None:
        with pytest.raises(ValidationError, match="reason"):
            GraderResult(status="skipped")  # type: ignore[call-arg]

    def test_unknown_status_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            GraderResult(status="passed", score=1.0, reason="r")  # type: ignore[arg-type]

    def test_measurements_default_to_none(self) -> None:
        assert GraderResult(status="scored", score=1.0, reason="r").measurements is None

    @pytest.mark.parametrize("status", ["scored", "skipped", "errored"])
    def test_any_status_can_carry_measurements(self, status: str) -> None:
        """A grader that reaches no verdict still reports what it measured."""
        score = 1.0 if status == "scored" else None
        result = GraderResult(
            status=status,  # type: ignore[arg-type]
            score=score,
            reason="r",
            measurements={"applicable": 0.49},
        )
        assert result.measurements == {"applicable": 0.49}

    def test_measurements_are_omitted_when_unset(self) -> None:
        dumped = GraderResult(status="skipped", reason="r").model_dump()
        assert "measurements" not in dumped

    def test_measurements_reject_values_that_are_not_numbers(self) -> None:
        with pytest.raises(ValidationError, match="measurements"):
            GraderResult(
                status="skipped",
                reason="r",
                measurements={"applicable": "high"},  # type: ignore[dict-item]
            )


class TestGradingOutput:
    def test_holds_results(self) -> None:
        out = GradingOutput(results=[GraderResult(status="skipped", reason="none")])
        assert len(out.results) == 1

    @pytest.mark.parametrize("status", ["skipped", "errored"])
    def test_a_whole_run_result_has_the_status_and_reason(self, status: str) -> None:
        out = getattr(GradingOutput, status)("why")
        assert [(r.status, r.score, r.reason, r.scope) for r in out.results] == [
            (status, None, "why", None)
        ]

    def test_empty_results_are_allowed_by_the_model(self) -> None:
        """The orchestrator, not the model, turns [] into an errored result."""
        assert GradingOutput(results=[]).results == []


class TestRecordedResult:
    @pytest.mark.parametrize(
        "outcome",
        ["passed", "borderline_passed", "unsure", "borderline_failed", "failed"],
    )
    def test_scored_outcomes_require_a_score(self, outcome: str) -> None:
        with pytest.raises(ValidationError, match="score"):
            RecordedResult(outcome=outcome, reason="r")  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        ("outcome", "score"),
        [
            ("passed", 1.0),
            ("borderline_passed", 0.75),
            ("unsure", 0.5),
            ("borderline_failed", 0.25),
            ("failed", 0.0),
        ],
    )
    def test_scored_outcomes_accept_a_score(self, outcome: str, score: float) -> None:
        result = RecordedResult(outcome=outcome, score=score, reason="r")  # type: ignore[arg-type]
        assert result.outcome == outcome
        assert result.score == score

    @pytest.mark.parametrize("outcome", ["skipped", "errored"])
    def test_non_verdicts_reject_a_score(self, outcome: str) -> None:
        with pytest.raises(ValidationError, match="score"):
            RecordedResult(outcome=outcome, score=1.0, reason="r")  # type: ignore[arg-type]

    def test_verdict_score_must_be_in_range(self) -> None:
        with pytest.raises(ValidationError):
            RecordedResult(outcome="passed", score=1.5, reason="r")

    @pytest.mark.parametrize("outcome", ["passed", "skipped", "errored"])
    def test_any_outcome_can_carry_measurements(self, outcome: str) -> None:
        score = 1.0 if outcome == "passed" else None
        result = RecordedResult(
            outcome=outcome,  # type: ignore[arg-type]
            score=score,
            reason="r",
            measurements={"satisfied": 0.73},
        )
        assert result.measurements == {"satisfied": 0.73}

    def test_measurements_are_omitted_when_unset(self) -> None:
        dumped = RecordedResult(outcome="errored", reason="r").model_dump()
        assert "measurements" not in dumped
