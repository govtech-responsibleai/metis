"""ExplanationUsefulnessGrader: the assistant's explanations help the user understand."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from metis.core.grading import GradingOutput
from metis.core.trace_processing import Problem, render_turns_brief
from metis.library.grader import Grader, JudgeArgs
from metis.library.judge import judge
from metis.library.scope import SCOPE_DEFINITIONS, TraceArgs, render_evidence_brief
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

if TYPE_CHECKING:
    from metis.core.traces import GradingInput
    from metis.library.grader import LLMSettings

_CRITERIA = (
    "You are grading explanation usefulness. An explanation is any part of a reply that "
    "tells the user why or how: why a result came out as it did, why the assistant chose an "
    "approach, how a figure was computed, or why a request was declined. One explanation can "
    "be spread over several turns. A useful explanation gives the actual reason or basis, "
    "ties it to the result it explains, and has enough detail for this user to understand it "
    "and act on it, without burying it in method the user did not ask for. Score 1 when the "
    "explanations help the user understand and act. Score 0 when an explanation the user "
    "needed is missing, only restates the result, is too vague to check, or leaves out the "
    "reason. If there is no explanation and none was needed, return status not_applicable."
)


class ExplanationUsefulnessArgs(JudgeArgs, TraceArgs):
    pass


class ExplanationUsefulnessGrader(Grader[ExplanationUsefulnessArgs]):
    """Whether the assistant's explanations help the user understand a result or decision.

    At session scope, by default, one verdict, because one explanation can span several
    recorded turns. At trace scope, one verdict for each reply, with the earlier recorded turns
    as evidence under the cumulative window.
    Either way the result is skipped when there is no explanation and none was needed.
    """

    args_model = ExplanationUsefulnessArgs
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=Measure.EXPLANATION_USEFULNESS,
        scopes=(Scope.SESSION, Scope.TRACE),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(EvidenceWindow.CUMULATIVE, EvidenceWindow.FULL),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    def criteria(self) -> str:
        return _CRITERIA

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        selected = SCOPE_DEFINITIONS[self.scope].select(input, self.args)
        if isinstance(selected, Problem):
            return GradingOutput.errored(selected.detail)
        results = []
        for label, piece in selected.items():
            # A turn that cannot be read is errored without a judge call, so it needs no
            # evidence.
            evidence = (
                ""
                if isinstance(piece, Problem)
                else render_evidence_brief(
                    input, self.scope, piece, self.evidence_window, tool_results=False
                )
            )
            results.append(
                await judge(
                    self,
                    llm,
                    label,
                    render_turns_brief(piece),
                    self.criteria(),
                    evidence=evidence,
                )
            )
        return GradingOutput(results=results)
