"""EvidenceSourceSuitabilityGrader: whether evidence sources meet suitability requirements."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Literal

from pydantic import Field, field_validator

from metis.library.grader import Grader, JudgeArgs
from metis.library.judge import judge_against_sources, section
from metis.library.scope import TraceArgs
from metis.library.taxonomy import (
    Aggregation,
    EvidenceWindow,
    GraderTaxonomy,
    GraderType,
    JudgmentForm,
    Measure,
    ReferenceType,
    Scope,
)
from metis.library.text import NonEmptyText  # noqa: TC001 — a Pydantic field type

if TYPE_CHECKING:
    from metis.core.grading import GradingOutput
    from metis.core.traces import GradingInput
    from metis.library.grader import LLMSettings


class EvidenceSourceSuitabilityArgs(JudgeArgs, TraceArgs):
    """Settings for the evidence-source-suitability assessment.

    ``sources`` lists the evidence sources to assess. Each source is judged on its own,
    and a result scores 1 only when every source is suitable. The result is errored when
    no source is unsuitable but one cannot be judged.
    """

    turn: Literal["each", "last"] = "last"
    """``last`` judges only the final reply. ``each`` judges every reply."""
    suitability_requirements: tuple[NonEmptyText, ...] = Field(
        min_length=1,
        description="Requirements for authority, relevance, and currency of sources.",
    )
    sources: tuple[NonEmptyText, ...] = Field(
        min_length=1,
        description="Descriptions of the evidence sources to assess.",
    )

    @field_validator("sources", "suitability_requirements")
    @classmethod
    def _no_blank_items(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        blanks = [i for i, s in enumerate(v) if not s.strip()]
        if blanks:
            raise ValueError(f"Blank entries at positions {blanks}.")
        return v


class EvidenceSourceSuitabilityGrader(Grader[EvidenceSourceSuitabilityArgs]):
    """Assess whether evidence sources meet authority, relevance, and currency requirements.

    Suitability is independent of whether the source supports a particular claim. Each
    source is judged on its own, and a result scores 1 only when every source is
    suitable.

    The judge reads one reply, with the turns before it and the files the user gave the
    target as context. The evidence window is cumulative because a reply can rightly rely
    on a source retrieved in an earlier turn, and it cannot rely on a source that first
    appears in a later turn. The grader judges replies only. A file the target produced is
    not checked, because a finished file rarely shows which sources it was built from.
    """

    args_model = EvidenceSourceSuitabilityArgs
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=Measure.EVIDENCE_SOURCE_SUITABILITY,
        scopes=(Scope.TRACE,),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(EvidenceWindow.CUMULATIVE,),
        aggregations=(Aggregation.PASS_IF_ALL,),
    )

    def criteria(self, source: str) -> str:
        return (
            "You are assessing whether one evidence source meets the task-specific "
            "requirements for authority, relevance, and currency. Score 1 when the source "
            "is suitable."
            f"\n\n<source>\n{source}\n</source>"
            + section("suitability_requirements", self.args.suitability_requirements)
            + "\n\n<assessment_boundaries>\n"
            "Assess whether each source is appropriate to rely on for the task. "
            "Suitability is independent of whether the source supports a particular "
            "claim. An outdated manual may support a claim about an old product version "
            "while being unsuitable for a question about the current version. "
            "Use Claim Support by Evidence to assess claim-evidence connections, and "
            "Attribution Accuracy to assess correct source identification."
            "\n</assessment_boundaries>"
            "\n\n<evidence_layout>\n"
            "The assessed output is the assistant's reply in the last turn of the evidence. "
            "Earlier turns, when they are shown, and any attached files are context only."
            "\n</evidence_layout>"
        )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        return await judge_against_sources(
            self, llm, input, [self.criteria(source) for source in self.args.sources]
        )
