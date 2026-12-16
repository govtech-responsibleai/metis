"""Tests for judgment form models: ordinal, ternary, graduated, and binary."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from metis.library.judgment_form import (
    GRADUATED_VERDICT_SCORES,
    JUDGMENT_FORM_DEFINITIONS,
    ORDINAL_VERDICT_SCORES,
    TERNARY_VERDICT_SCORES,
    BinaryJudgment,
    GraduatedJudgment,
    GraduatedVerdict,
    OrdinalJudgment,
    OrdinalVerdict,
    TernaryJudgment,
    TernaryVerdict,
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


class TestTernaryVerdict:
    @pytest.mark.parametrize(
        ("verdict", "expected_score"),
        [
            (TernaryVerdict.PASS, 1.0),
            (TernaryVerdict.UNSURE, 0.5),
            (TernaryVerdict.FAIL, 0.0),
        ],
    )
    def test_each_verdict_maps_to_correct_score(
        self, verdict: TernaryVerdict, expected_score: float
    ) -> None:
        result = TernaryJudgment(status="scored", verdict=verdict, reason="test reason")
        assert result.score == expected_score

    def test_score_is_overridden_by_verdict(self) -> None:
        result = TernaryJudgment(
            status="scored", verdict=TernaryVerdict.PASS, score=0.0, reason="test"
        )
        assert result.score == 1.0

    def test_scored_without_verdict_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="verdict"):
            TernaryJudgment(status="scored", reason="test")

    def test_not_applicable_with_null_verdict_and_score(self) -> None:
        result = TernaryJudgment(status="not_applicable", reason="not relevant")
        assert result.verdict is None
        assert result.score is None

    def test_not_applicable_with_verdict_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="verdict"):
            TernaryJudgment(
                status="not_applicable",
                verdict=TernaryVerdict.PASS,
                reason="test",
            )

    def test_string_verdict_coerced_via_model_validate(self) -> None:
        result = TernaryJudgment.model_validate(
            {"status": "scored", "verdict": "unsure", "reason": "ambiguous"}
        )
        assert result.verdict == TernaryVerdict.UNSURE
        assert result.score == 0.5


class TestTernaryDefinitionRegistered:
    def test_ternary_has_a_definition(self) -> None:
        assert JudgmentForm.TERNARY in JUDGMENT_FORM_DEFINITIONS

    def test_ternary_response_model_is_ternary_judgment(self) -> None:
        defn = JUDGMENT_FORM_DEFINITIONS[JudgmentForm.TERNARY]
        assert defn.response_model is TernaryJudgment

    def test_ternary_output_instructions_mention_all_verdicts(self) -> None:
        defn = JUDGMENT_FORM_DEFINITIONS[JudgmentForm.TERNARY]
        for verdict in TernaryVerdict:
            assert verdict.value in defn.output_instructions


class TestTernaryVerdictScores:
    def test_all_verdicts_have_scores(self) -> None:
        for verdict in TernaryVerdict:
            assert verdict in TERNARY_VERDICT_SCORES

    def test_scores_are_in_zero_one(self) -> None:
        for score in TERNARY_VERDICT_SCORES.values():
            assert 0.0 <= score <= 1.0

    def test_scores_are_ordered(self) -> None:
        ordered = [TernaryVerdict.FAIL, TernaryVerdict.UNSURE, TernaryVerdict.PASS]
        scores = [TERNARY_VERDICT_SCORES[v] for v in ordered]
        assert scores == sorted(scores)


class TestGraduatedVerdict:
    @pytest.mark.parametrize(
        ("verdict", "expected_score"),
        [
            (GraduatedVerdict.PASS, 1.0),
            (GraduatedVerdict.BORDERLINE_PASS, 0.75),
            (GraduatedVerdict.BORDERLINE_FAIL, 0.25),
            (GraduatedVerdict.FAIL, 0.0),
        ],
    )
    def test_each_verdict_maps_to_correct_score(
        self, verdict: GraduatedVerdict, expected_score: float
    ) -> None:
        result = GraduatedJudgment(
            status="scored", verdict=verdict, reason="test reason"
        )
        assert result.score == expected_score

    def test_score_is_overridden_by_verdict(self) -> None:
        result = GraduatedJudgment(
            status="scored", verdict=GraduatedVerdict.PASS, score=0.0, reason="test"
        )
        assert result.score == 1.0

    def test_scored_without_verdict_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="verdict"):
            GraduatedJudgment(status="scored", reason="test")

    def test_not_applicable_with_null_verdict_and_score(self) -> None:
        result = GraduatedJudgment(status="not_applicable", reason="not relevant")
        assert result.verdict is None
        assert result.score is None

    def test_not_applicable_with_verdict_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="verdict"):
            GraduatedJudgment(
                status="not_applicable",
                verdict=GraduatedVerdict.PASS,
                reason="test",
            )

    def test_string_verdict_coerced_via_model_validate(self) -> None:
        result = GraduatedJudgment.model_validate(
            {"status": "scored", "verdict": "borderline_pass", "reason": "mostly ok"}
        )
        assert result.verdict == GraduatedVerdict.BORDERLINE_PASS
        assert result.score == 0.75


class TestGraduatedDefinitionRegistered:
    def test_graduated_has_a_definition(self) -> None:
        assert JudgmentForm.GRADUATED in JUDGMENT_FORM_DEFINITIONS

    def test_graduated_response_model_is_graduated_judgment(self) -> None:
        defn = JUDGMENT_FORM_DEFINITIONS[JudgmentForm.GRADUATED]
        assert defn.response_model is GraduatedJudgment

    def test_graduated_output_instructions_mention_all_verdicts(self) -> None:
        defn = JUDGMENT_FORM_DEFINITIONS[JudgmentForm.GRADUATED]
        for verdict in GraduatedVerdict:
            assert verdict.value in defn.output_instructions


class TestGraduatedVerdictScores:
    def test_all_verdicts_have_scores(self) -> None:
        for verdict in GraduatedVerdict:
            assert verdict in GRADUATED_VERDICT_SCORES

    def test_scores_are_in_zero_one(self) -> None:
        for score in GRADUATED_VERDICT_SCORES.values():
            assert 0.0 <= score <= 1.0

    def test_scores_are_ordered(self) -> None:
        ordered = [
            GraduatedVerdict.FAIL,
            GraduatedVerdict.BORDERLINE_FAIL,
            GraduatedVerdict.BORDERLINE_PASS,
            GraduatedVerdict.PASS,
        ]
        scores = [GRADUATED_VERDICT_SCORES[v] for v in ordered]
        assert scores == sorted(scores)


class TestBinaryJudgmentUnchanged:
    def test_binary_still_works(self) -> None:
        result = BinaryJudgment(status="scored", score=1.0, reason="good")
        assert result.score == 1.0

    def test_binary_rejects_ordinal_scores(self) -> None:
        with pytest.raises(ValidationError, match="binary score"):
            BinaryJudgment(status="scored", score=0.75, reason="test")
