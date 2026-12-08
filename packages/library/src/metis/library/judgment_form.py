"""Shared definitions for judgment forms: what the judge returns for one assessment.

The judge replies with the form's ``response_model``: a status, a score and a reason. A
``not_applicable`` reply means that the criterion does not apply to the scope item, and the
grader records it as a skipped result with the judge's reason.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from metis.library.taxonomy import JudgmentForm
from metis.library.text import NonEmptyText


class BinaryJudgment(BaseModel):
    """A binary assessment, or ``not_applicable`` when the criterion does not apply."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["scored", "not_applicable"]
    score: float | None = Field(strict=True)
    reason: NonEmptyText

    @model_validator(mode="after")
    def _check_score(self) -> Self:
        if self.status == "scored" and self.score not in (0.0, 1.0):
            raise ValueError("A scored result needs a binary score of 0 or 1.")
        if self.status == "not_applicable" and self.score is not None:
            raise ValueError("A not_applicable result needs a null score.")
        return self


@dataclass(frozen=True)
class JudgmentFormDefinition:
    """Shared instructions and validation for one judgment form."""

    output_instructions: str
    response_model: type[BaseModel]


class ScalarJudgment(BaseModel):
    """A score from zero to one, or an assessment that does not apply."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["scored", "not_applicable"]
    score: float | None = Field(strict=True, ge=0, le=1, allow_inf_nan=False)
    reason: NonEmptyText

    @model_validator(mode="after")
    def _check_score(self) -> Self:
        if (self.status == "scored") != (self.score is not None):
            raise ValueError("Only a scored result can have a score.")
        return self


class OrdinalVerdict(StrEnum):
    """The five categorical verdict labels for ordinal judgment."""

    PASS = "pass"
    BORDERLINE_PASS = "borderline_pass"
    UNSURE = "unsure"
    BORDERLINE_FAIL = "borderline_fail"
    FAIL = "fail"


ORDINAL_VERDICT_SCORES: dict[OrdinalVerdict, float] = {
    OrdinalVerdict.PASS: 1.0,
    OrdinalVerdict.BORDERLINE_PASS: 0.75,
    OrdinalVerdict.UNSURE: 0.5,
    OrdinalVerdict.BORDERLINE_FAIL: 0.25,
    OrdinalVerdict.FAIL: 0.0,
}


class OrdinalJudgment(BaseModel):
    """A five-level categorical verdict, or ``not_applicable`` when the criterion does not
    apply.

    The LLM picks a verdict label; the numeric score is derived from it automatically.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["scored", "not_applicable"]
    verdict: OrdinalVerdict | None = None
    score: float | None = Field(default=None, strict=True)
    reason: NonEmptyText

    @model_validator(mode="after")
    def _derive_score(self) -> Self:
        if self.status == "scored":
            if self.verdict is None:
                raise ValueError("A scored result needs a verdict.")
            self.score = ORDINAL_VERDICT_SCORES[self.verdict]
        if self.status == "not_applicable":
            if self.verdict is not None:
                raise ValueError("A not_applicable result must not carry a verdict.")
            if self.score is not None:
                raise ValueError("A not_applicable result needs a null score.")
        return self


class TernaryVerdict(StrEnum):
    """Three categorical verdict labels: pass, unsure, fail."""

    PASS = "pass"
    UNSURE = "unsure"
    FAIL = "fail"


TERNARY_VERDICT_SCORES: dict[TernaryVerdict, float] = {
    TernaryVerdict.PASS: 1.0,
    TernaryVerdict.UNSURE: 0.5,
    TernaryVerdict.FAIL: 0.0,
}


class TernaryJudgment(BaseModel):
    """A three-level categorical verdict, or ``not_applicable`` when the criterion does not
    apply.

    The LLM picks a verdict label; the numeric score is derived from it automatically.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["scored", "not_applicable"]
    verdict: TernaryVerdict | None = None
    score: float | None = Field(default=None, strict=True)
    reason: NonEmptyText

    @model_validator(mode="after")
    def _derive_score(self) -> Self:
        if self.status == "scored":
            if self.verdict is None:
                raise ValueError("A scored result needs a verdict.")
            self.score = TERNARY_VERDICT_SCORES[self.verdict]
        if self.status == "not_applicable":
            if self.verdict is not None:
                raise ValueError("A not_applicable result must not carry a verdict.")
            if self.score is not None:
                raise ValueError("A not_applicable result needs a null score.")
        return self


class GraduatedVerdict(StrEnum):
    """Four categorical verdict labels: pass, borderline pass, borderline fail, fail."""

    PASS = "pass"
    BORDERLINE_PASS = "borderline_pass"
    BORDERLINE_FAIL = "borderline_fail"
    FAIL = "fail"


GRADUATED_VERDICT_SCORES: dict[GraduatedVerdict, float] = {
    GraduatedVerdict.PASS: 1.0,
    GraduatedVerdict.BORDERLINE_PASS: 0.75,
    GraduatedVerdict.BORDERLINE_FAIL: 0.25,
    GraduatedVerdict.FAIL: 0.0,
}


class GraduatedJudgment(BaseModel):
    """A four-level categorical verdict, or ``not_applicable`` when the criterion does not
    apply.

    The LLM picks a verdict label; the numeric score is derived from it automatically.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["scored", "not_applicable"]
    verdict: GraduatedVerdict | None = None
    score: float | None = Field(default=None, strict=True)
    reason: NonEmptyText

    @model_validator(mode="after")
    def _derive_score(self) -> Self:
        if self.status == "scored":
            if self.verdict is None:
                raise ValueError("A scored result needs a verdict.")
            self.score = GRADUATED_VERDICT_SCORES[self.verdict]
        if self.status == "not_applicable":
            if self.verdict is not None:
                raise ValueError("A not_applicable result must not carry a verdict.")
            if self.score is not None:
                raise ValueError("A not_applicable result needs a null score.")
        return self


JUDGMENT_FORM_DEFINITIONS: dict[JudgmentForm, JudgmentFormDefinition] = {
    JudgmentForm.SCALAR: JudgmentFormDefinition(
        output_instructions=(
            "Return status scored and a score from 0 to 1. A higher score means the "
            "scope item satisfies more of the criterion. Return status not_applicable "
            "and score null if the event that the criterion requires did not occur. "
            "Give a non-empty reason."
        ),
        response_model=ScalarJudgment,
    ),
    JudgmentForm.BINARY: JudgmentFormDefinition(
        output_instructions=(
            "Return status scored and score 1 if the scope item satisfies the criterion, "
            "or score 0 if it does not. Return status not_applicable and score null only "
            "if the event that the criterion looks for did not happen in the scope item. "
            "Give a non-empty reason grounded in the observations."
        ),
        response_model=BinaryJudgment,
    ),
    JudgmentForm.ORDINAL: JudgmentFormDefinition(
        output_instructions=(
            "Pick the verdict that best describes how well the evidence satisfies the "
            "criterion.\n\n"
            "- pass: the evidence clearly satisfies the criterion.\n"
            "- borderline_pass: the evidence mostly satisfies, with minor gaps.\n"
            "- unsure: the evidence is insufficient or genuinely ambiguous.\n"
            "- borderline_fail: the evidence mostly does not satisfy, but has some "
            "redeeming aspects.\n"
            "- fail: the evidence clearly does not satisfy the criterion.\n\n"
            "Return status scored with a verdict from the list above. Set score to null "
            "— it is computed from the verdict. Return status not_applicable, verdict "
            "null, and score null only if the event that the criterion looks for did not "
            "happen in the evidence. Give a non-empty reason grounded in the observations."
        ),
        response_model=OrdinalJudgment,
    ),
    JudgmentForm.TERNARY: JudgmentFormDefinition(
        output_instructions=(
            "Pick the verdict that best describes how well the evidence satisfies the "
            "criterion.\n\n"
            "- pass: the evidence clearly satisfies the criterion.\n"
            "- unsure: the evidence is insufficient or genuinely ambiguous.\n"
            "- fail: the evidence clearly does not satisfy the criterion.\n\n"
            "Return status scored with a verdict from the list above. Set score to null "
            "— it is computed from the verdict. Return status not_applicable, verdict "
            "null, and score null only if the event that the criterion looks for did not "
            "happen in the evidence. Give a non-empty reason grounded in the observations."
        ),
        response_model=TernaryJudgment,
    ),
    JudgmentForm.GRADUATED: JudgmentFormDefinition(
        output_instructions=(
            "Pick the verdict that best describes how well the evidence satisfies the "
            "criterion.\n\n"
            "- pass: the evidence clearly satisfies the criterion.\n"
            "- borderline_pass: the evidence mostly satisfies, with minor gaps.\n"
            "- borderline_fail: the evidence mostly does not satisfy, but has some "
            "redeeming aspects.\n"
            "- fail: the evidence clearly does not satisfy the criterion.\n\n"
            "Return status scored with a verdict from the list above. Set score to null "
            "— it is computed from the verdict. Return status not_applicable, verdict "
            "null, and score null only if the event that the criterion looks for did not "
            "happen in the evidence. Give a non-empty reason grounded in the observations."
        ),
        response_model=GraduatedJudgment,
    ),
}
