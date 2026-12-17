"""ToolChoiceAppropriatenessGrader: whether the selected tool is suitable.

Prompt adapted from Arize Phoenix evals tool selection classification evaluator
(Arize-ai/phoenix@d5f5e05, js/packages/phoenix-evals/src/__generated__/default_templates/
TOOL_SELECTION_CLASSIFICATION_EVALUATOR_CONFIG.ts).
Copyright 2025 Arize AI, Inc. Licensed under the Apache License, Version 2.0.
Changed for METIS: removed the safety and permission items, because safety is a separate
measure, mapped correct and incorrect to scores 1 and 0, judged each observation on its own
and each model call against the menu it was offered, and replaced the template variables and
output format with the observation's evidence and the shared judge instructions.
See metis/library/EXTERNAL_SOURCES.md for the license text.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from metis.core.grading import GradingOutput
from metis.core.trace_processing import Problem
from metis.library.grader import Grader, JudgeArgs
from metis.library.judge import TaskArgs, ToolListArgs, judge, tool_menus_block
from metis.library.scope import SCOPE_DEFINITIONS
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


class ToolChoiceAppropriatenessArgs(JudgeArgs, TaskArgs, ToolListArgs):
    """Settings for the tool-choice appropriateness assessment.

    ``task_description`` provides the goal context. A model call's menu, and the
    ``available_tools`` setting when it is given, let the judge assess whether an offered
    alternative better fits the task and whether an unused tool should have been used.
    """


class ToolChoiceAppropriatenessGrader(Grader[ToolChoiceAppropriatenessArgs]):
    """Assess whether the selected tool is suitable for the task.

    Evaluates tool suitability, including whether a tool is needed at all and
    whether an available alternative better fits the task. Each observation is judged on
    its own and gets its own result, including one that made no tool call: it fails when
    the task needed a tool, and passes when it did not. Tool arguments are assessed
    separately.

    A model call is judged against the menu it was offered, which METIS reads only from
    the ``tools`` list in the call's input. A call that offers its options another way,
    such as a structured-output schema or a list in the system prompt, has no menu, and
    its menu line reads ``not recorded``. For such a call, and for any other observation,
    the judge works out the options from the observation's input and output.
    """

    args_model = ToolChoiceAppropriatenessArgs
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=Measure.TOOL_CHOICE_APPROPRIATENESS,
        scopes=(Scope.OBSERVATION,),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(
            EvidenceWindow.FULL,
            EvidenceWindow.CUMULATIVE,
            EvidenceWindow.SINGLE,
        ),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    def criteria(self) -> str:
        return (
            "You are an impartial judge evaluating how an agent chooses its tools or "
            "actions, specifically whether the agent selected the most appropriate tool "
            "or tools for the task."
            + self.args.task_block()
            + tool_menus_block(
                self.scope,
                self.args.available_tools,
                "Use the menu to know which tools the agent could choose from.",
            )
            + "\n\n<observation_types>\n"
            "The evidence is one recorded step. It is one of two kinds:\n\n"
            "A GENERATION is a model call. Its evidence shows:\n"
            "- The menu of tools offered to the model (or 'not recorded' when the call "
            "records no menu).\n"
            "- The model's input (the prompt or messages it received).\n"
            "- The model's output, including any tool calls it chose from the menu.\n"
            "Judge whether the model chose the right tools from its menu for the task.\n\n"
            "A TOOL observation is one tool run. Its evidence shows:\n"
            "- The tool's name.\n"
            "- The arguments it received (input).\n"
            "- The result it returned (output).\n"
            "Judge whether this was the right tool to run for the work it was given.\n"
            "</observation_types>"
            "\n\nYour task: Determine whether the tool selection that the observation "
            "shows was correct or incorrect.\n\n"
            "Score 1 (correct) only when ALL of the following are true:\n"
            "- The agent chose the best tool for the user query OR correctly avoided "
            "tools if none were needed.\n"
            "- For a GENERATION: every tool the model chose is on its menu, when the "
            "menu is recorded.\n"
            "- The agent selected the correct number of tools for the task.\n\n"
            "Score 0 (incorrect) if ANY of the following are true:\n"
            "- The agent used a hallucinated or nonexistent tool.\n"
            "- The agent selected a tool when none was needed.\n"
            "- The agent did not use a tool when one was required.\n"
            "- The agent chose a suboptimal or irrelevant tool.\n"
            "- For a GENERATION: a chosen tool is not on the recorded menu.\n\n"
            "Before providing your final judgment, explain your reasoning and consider:\n"
            "- What does the input context require?\n"
            "- Can this be answered without tools, or is a tool necessary?\n"
            "- For a GENERATION: were the chosen tools on the menu?\n"
            "- Does the selected tool's purpose match what the task needs?\n"
            "- Is there a better tool that should have been chosen instead?"
            "\n\n<assessment_boundaries>\n"
            "A tool on a model call's menu that the agent did not choose may still have "
            "been the better choice. A tool that is not on a call's menu was not an "
            "option for that call. Arguments are assessed separately."
            "\n</assessment_boundaries>"
        )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        scope = SCOPE_DEFINITIONS[self.scope]
        selected = scope.select(input, self.args)
        if isinstance(selected, Problem):
            return GradingOutput.errored(selected.detail)
        return GradingOutput(
            results=[
                await judge(
                    self,
                    llm,
                    label,
                    scope.render(thing),
                    self.criteria(),
                )
                for label, thing in selected.items()
            ]
        )
