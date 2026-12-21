"""ToolChoiceAppropriatenessGrader: whether the selected tool is suitable.

Prompt adapted from Arize Phoenix evals tool selection classification evaluator
(Arize-ai/phoenix@d5f5e05, js/packages/phoenix-evals/src/__generated__/default_templates/
TOOL_SELECTION_CLASSIFICATION_EVALUATOR_CONFIG.ts).
Copyright 2025 Arize AI, Inc. Licensed under the Apache License, Version 2.0.
Changed for METIS: removed the safety and permission items, because safety is a separate
measure, mapped correct and incorrect to scores 1 and 0, judged each model call on its own,
with the session before it as context by default, and against the menu it was offered,
and replaced the template variables and output format with the model call and the shared
judge instructions.
See metis/library/EXTERNAL_SOURCES.md for the license text.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from metis.core.grading import GraderResult, GradingOutput
from metis.core.trace_processing import GenerationObservation, Problem
from metis.library.grader import Grader, JudgeArgs
from metis.library.judge import judge, tool_menus_block
from metis.library.scope import SCOPE_DEFINITIONS, render_evidence_brief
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
    from metis.core.trace_processing import Turn
    from metis.core.traces import GradingInput, Observation
    from metis.library.grader import LLMSettings

_NOT_A_MODEL_CALL = (
    "Not a model call (GENERATION observation), so it made no tool choice."
)
_OFFERED_NO_TOOLS = "Offered no tools, so it made no tool choice."
_NO_INPUT_UNDER_SINGLE = (
    "The model call's input was not recorded, and the single window shows nothing "
    "else, so its tool choice cannot be judged."
)


class ToolChoiceAppropriatenessArgs(JudgeArgs):
    """Settings for the tool-choice appropriateness assessment.

    The grader takes only the shared settings. Each model call's menu, read from the trace,
    says what that call could choose from.
    """


class ToolChoiceAppropriatenessGrader(Grader[ToolChoiceAppropriatenessArgs]):
    """Assess whether the selected tool is suitable for the task.

    Evaluates tool suitability, including whether a tool is needed at all and whether an
    offered alternative clearly fits the task better. Each model call (``GENERATION``
    observation) that was offered tools, or whose menu was not recorded, is judged on its
    own and gets its own result. Under the cumulative window, the default, the judge reads
    the session before the call as context. Under the single window it reads only the call.
    A call that chose no tool fails when the task needed one, and passes when it did not.
    Every other observation, such as a tool run or a model call offered no tools, gets a
    skipped result, because it makes no choice. Tool arguments are assessed separately.

    A model call is judged against the menu it was offered, which METIS reads only from
    the ``tools`` list in the call's input. A call that offers its options another way,
    such as a structured-output schema or a list in the system prompt, has no menu, and
    its menu line reads ``not recorded``. For such a call, the judge works out the options
    from the call's input and output.

    Two cases are settled without a judge call:

    - *A tool that is not on a recorded menu*: the call fails, because the check is
      certain.
    - *A call whose input was not recorded, under the single window*: the call is
      skipped, because the judge would see the choice but not the request.
    """

    args_model = ToolChoiceAppropriatenessArgs
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=Measure.TOOL_CHOICE_APPROPRIATENESS,
        scopes=(Scope.OBSERVATION,),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(EvidenceWindow.CUMULATIVE, EvidenceWindow.SINGLE),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    def criteria(self) -> str:
        return (
            "You are an impartial judge evaluating how an agent chooses its tools or "
            "actions, specifically whether the agent selected appropriate tools for the "
            "task. An agent may choose through function calling or through structured "
            "output."
            + tool_menus_block(
                self.scope,
                (),
                "Use the menu to know which tools the agent could choose from.",
            )
            + "\n\nYour task: Determine whether the tool selection that the model call "
            "shows was correct or incorrect based on:\n"
            "- The context in the model call's input, and in <evidence> when it is "
            "given\n"
            "- The model call's menu\n"
            "- The tool or tools chosen, or the reply when none was, in the model "
            "call's output\n\n"
            "Score 1 (correct) only when ALL of the following are true:\n"
            "- The agent chose a tool that suits the user query OR correctly avoided "
            "tools if none were needed.\n"
            "- The tool name is on the menu of the call that chose it, when that menu is "
            "recorded.\n"
            "- The agent selected the correct number of tools for the task.\n\n"
            "Score 0 (incorrect) if ANY of the following are true:\n"
            "- The agent used a hallucinated or nonexistent tool.\n"
            "- The agent selected a tool when none was needed.\n"
            "- The agent did not use a tool when one was required.\n"
            "- The agent chose an irrelevant tool.\n"
            "- A clearly better-suited tool on the menu was not chosen.\n"
            "- The tool name is not on the recorded menu of the call that chose it.\n\n"
            "Before providing your final judgment, explain your reasoning and consider:\n"
            "- What does the input context require?\n"
            "- Can this be answered without tools, or is a tool necessary?\n"
            "- If a model call selected a tool, was it on that call's menu?\n"
            "- Does the selected tool's description match the user's needs?\n"
            "- Is there a clearly better-suited tool on the menu that should have been "
            "chosen instead?\n\n"
            "If the score is 0, name the kind of mistake in your reason: more tools than "
            "needed, a well-suited tool left out, or a poorly matched tool chosen."
            "\n\n<assessment_boundaries>\n"
            "A tool on a call's menu that the agent did not use may still have been the "
            "better choice. A tool that is not on a call's menu was not an option for it, "
            "even if the agent is offered it on another call. Arguments are assessed "
            "separately."
            "\n</assessment_boundaries>"
        )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        scope = SCOPE_DEFINITIONS[self.scope]
        selected = scope.select(input, self.args)
        if isinstance(selected, Problem):
            return GradingOutput.errored(selected.detail)
        results: list[GraderResult] = []
        for label, item in selected.items():
            settled = self._settled_without_judge(label, item)
            if settled is not None:
                results.append(settled)
                continue
            evidence = render_evidence_brief(
                input, self.scope, item, self.evidence_window
            )
            results.append(
                await judge(
                    self,
                    llm,
                    label,
                    scope.render(item),
                    self.criteria(),
                    evidence=evidence,
                )
            )
        return GradingOutput(results=results)

    def _settled_without_judge(
        self, label: str, item: tuple[Turn, Observation]
    ) -> GraderResult | None:
        """The result for a scope item that needs no judge call, or ``None`` when the
        judge must decide."""
        _, observation = item
        if not isinstance(observation, GenerationObservation):
            return GraderResult(status="skipped", scope=label, reason=_NOT_A_MODEL_CALL)
        offered = observation.offered_tools
        if offered is not None:
            # A recorded menu makes an invented tool a set check, so the judge is not
            # needed. This also covers a call offered no tools that still chose one.
            names = {tool.name for tool in offered}
            invented = [c.name for c in observation.chosen_tools if c.name not in names]
            if invented:
                return GraderResult(
                    status="scored",
                    score=0.0,
                    scope=label,
                    reason="Chose a tool that is not on the menu this model call was "
                    f"offered: {', '.join(invented)}.",
                )
            if not offered:
                return GraderResult(
                    status="skipped", scope=label, reason=_OFFERED_NO_TOOLS
                )
        if self.evidence_window == EvidenceWindow.SINGLE and observation.input in (
            None,
            "",
            {},
            [],
        ):
            return GraderResult(
                status="skipped", scope=label, reason=_NO_INPUT_UNDER_SINGLE
            )
        return None
