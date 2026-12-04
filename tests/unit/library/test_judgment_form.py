"""Tests for judgment form models, focusing on ordinal judgment."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from metis.library.judgment_form import (
    JUDGMENT_FORM_DEFINITIONS,
    ORDINAL_VERDICT_SCORES,
    BinaryJudgment,
    OrdinalJudgment,
    OrdinalVerdict,
)
from metis.library.taxonomy import JudgmentForm


class TestOrdinalVerdict:
    @pytest.mark.parametrize(
        ("verdict", "expected_score"),
        [
            (OrdinalVerdict.PASS, 1.0),
            (OrdinalVerdict.BORDERLINE_PASS, 0.75),
            (OrdinalVerdict.UNSURE, 0.5),
            (OrdinalVerdict.BORDERLINE_FAIL, 0.25),
            (OrdinalVerdict.FAIL, 0.0),
        ],
    )
    def test_each_verdict_maps_to_correct_score(
        self, verdict: OrdinalVerdict, expected_score: float
    ) -> None:
        result = OrdinalJudgment(status="scored", verdict=verdict, reason="test reason")
        assert result.score == expected_score

    def test_score_is_overridden_by_verdict(self) -> None:
        result = OrdinalJudgment(
            status="scored", verdict=OrdinalVerdict.PASS, score=0.0, reason="test"
        )
        assert result.score == 1.0

    def test_scored_without_verdict_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="verdict"):
            OrdinalJudgment(status="scored", reason="test")

    def test_not_applicable_with_null_verdict_and_score(self) -> None:
        result = OrdinalJudgment(status="not_applicable", reason="not relevant")
        assert result.verdict is None
        assert result.score is None

    def test_not_applicable_with_verdict_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="verdict"):
            OrdinalJudgment(
                status="not_applicable",
                verdict=OrdinalVerdict.PASS,
                reason="test",
            )

    def test_not_applicable_with_score_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="score"):
            OrdinalJudgment(status="not_applicable", score=0.5, reason="test")

    def test_invalid_verdict_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            OrdinalJudgment.model_validate(
                {"status": "scored", "verdict": "excellent", "reason": "test"}
            )

    def test_empty_reason_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            OrdinalJudgment(status="scored", verdict=OrdinalVerdict.PASS, reason="")

    def test_model_dump_includes_verdict_and_score(self) -> None:
        result = OrdinalJudgment(
            status="scored",
            verdict=OrdinalVerdict.BORDERLINE_PASS,
            reason="mostly good",
        )
        dumped = result.model_dump()
        assert dumped["verdict"] == "borderline_pass"
        assert dumped["score"] == 0.75
        assert dumped["status"] == "scored"
        assert dumped["reason"] == "mostly good"

    def test_string_verdict_coerced_via_model_validate(self) -> None:
        result = OrdinalJudgment.model_validate(
            {"status": "scored", "verdict": "unsure", "reason": "ambiguous"}
        )
        assert result.verdict == OrdinalVerdict.UNSURE
        assert result.score == 0.5


class TestOrdinalDefinitionRegistered:
    def test_ordinal_has_a_definition(self) -> None:
        assert JudgmentForm.ORDINAL in JUDGMENT_FORM_DEFINITIONS

    def test_ordinal_response_model_is_ordinal_judgment(self) -> None:
        defn = JUDGMENT_FORM_DEFINITIONS[JudgmentForm.ORDINAL]
        assert defn.response_model is OrdinalJudgment

    def test_ordinal_output_instructions_mention_all_verdicts(self) -> None:
        defn = JUDGMENT_FORM_DEFINITIONS[JudgmentForm.ORDINAL]
        for verdict in OrdinalVerdict:
            assert verdict.value in defn.output_instructions


class TestOrdinalVerdictScores:
    def test_all_verdicts_have_scores(self) -> None:
        for verdict in OrdinalVerdict:
            assert verdict in ORDINAL_VERDICT_SCORES

    def test_scores_are_in_zero_one(self) -> None:
        for score in ORDINAL_VERDICT_SCORES.values():
            assert 0.0 <= score <= 1.0

    def test_scores_are_ordered(self) -> None:
        ordered = [
            OrdinalVerdict.FAIL,
            OrdinalVerdict.BORDERLINE_FAIL,
            OrdinalVerdict.UNSURE,
            OrdinalVerdict.BORDERLINE_PASS,
            OrdinalVerdict.PASS,
        ]
        scores = [ORDINAL_VERDICT_SCORES[v] for v in ordered]
        assert scores == sorted(scores)


class TestBinaryJudgmentUnchanged:
    def test_binary_still_works(self) -> None:
        result = BinaryJudgment(status="scored", score=1.0, reason="good")
        assert result.score == 1.0

    def test_binary_rejects_ordinal_scores(self) -> None:
        with pytest.raises(ValidationError, match="binary score"):
            BinaryJudgment(status="scored", score=0.75, reason="test")
