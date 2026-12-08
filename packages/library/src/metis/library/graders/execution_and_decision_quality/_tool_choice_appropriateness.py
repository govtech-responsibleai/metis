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

Prompt adapted from DeepEval tool selection score
(confident-ai/deepeval@d6cd78a,
deepeval/metrics/tool_correctness/templates/get_tool_selection_score.txt).
Copyright 2024 Confident AI Inc. Licensed under the Apache License, Version 2.0.
Changed for METIS: only two ideas are kept. "Obviously better-suited tools ignored" becomes
the rule that a call fails when a clearly better-suited tool on its menu was not chosen.
The over-selection, under-selection and mis-selection kinds become the kinds of mistake
that the judge names when it fails a call. The score stays binary, and the 0 to 1 scoring
guide, the JSON output format and the template variables are removed.
See metis/library/EXTERNAL_SOURCES.md for the license text.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from pydantic import Field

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
    from metis.core.trace_processing import OfferedTool, Turn
    from metis.core.traces import GradingInput, Observation
    from metis.library.grader import LLMSettings

_NOT_A_MODEL_CALL = (
    "Not a model call (GENERATION observation), so it made no tool choice."
)
_NO_TOOLS_LISTED = (
    "This model call's input lists no tools, so it has no menu to judge against. Set "
    "require_tool_menu to false to let the judge find the choices in the call's "
    "instructions."
)
_NO_INPUT_UNDER_SINGLE = (
    "The model call's input was not recorded, and the single window shows nothing "
    "else, so its tool choice cannot be judged."
)


class ToolChoiceAppropriatenessArgs(JudgeArgs):
    """Settings for the tool-choice appropriateness assessment.

    Each model call's menu, read from the trace, says what that call could choose from.
    ``require_tool_menu`` decides whether a call whose input lists no tools is skipped or
    judged.
    """

    require_tool_menu: bool = Field(
        default=True,
        description=(
            "Whether a model call's input must list at least one tool for the call to "
            "be judged. True: a call with an empty tool list or no `tools` key is "
            "skipped. False: every model call goes to the judge, which finds the choices "
            "in the call's instructions, as when an app offers them through structured "
            "output. Leave it on: results with it off depend on the judge reading the "
            "instructions, which has not been validated."
        ),
    )


class ToolChoiceAppropriatenessGrader(Grader[ToolChoiceAppropriatenessArgs]):
    """Assess whether each model call (``GENERATION`` observation) chose a tool that suits
    the task. Only model calls are judged, because a tool choice happens only there. Every
    other observation, such as a tool run (``TOOL``), an agent run (``AGENT``) or a
    ``SPAN``, gets a skipped result. Here a model call's tool list is the ``tools`` list in
    its input, which an app sends when it uses the model provider's tool calling (also
    called function calling), and a tool choice is a tool call in the model's reply, such
    as an entry in its ``tool_calls``. By default, a model call whose input lists no tools
    is skipped too, either because its tool list is empty (``"tools": []``) or because it
    has no ``tools`` key. Some apps don't use tool calling and offer their choices in the
    model's instructions instead, and the model replies with its choice as text or JSON.
    To judge such calls, set ``require_tool_menu: false`` in the criterion's
    ``grader_args``: every model call then goes to the judge, which finds the choices in
    the instructions it reads and skips a call that had nothing to choose. Leave the
    setting on unless you need this. With it off, the judge has to work out from free-form
    instructions whether the call had a choice, what the options were and what it picked,
    and how well it does that has not been validated. Under either setting, a call that
    chose a tool its tool list does not offer fails without a judge call.

    Evaluates tool suitability, including whether a tool is needed at all and whether an
    offered alternative clearly fits the task better. Each model call whose input lists at
    least one tool is judged on its own and gets its own result. With
    ``require_tool_menu`` off, so is every other model call. Under the cumulative window,
    the default, the judge reads the session before the call as context. Under the single
    window it reads only the call. A call that was offered tools or actions and chose no
    tool fails when the task needed one, and passes when it did not. With
    ``require_tool_menu`` off, the judge skips a call that was given nothing to choose
    from, such as one that only transcribes a document or writes a summary. Tool
    arguments are assessed separately.

    A model call is judged against the menu it was offered, which METIS reads only from
    the ``tools`` list in the call's input. A call that offers its options another way,
    such as a structured-output schema or a list in the system prompt, lists no tools, and
    its menu line reads ``none`` or ``not recorded``. With ``require_tool_menu`` off, the
    judge works out the options for such a call from the call's input and output.

    Three cases are settled without a judge call:

    - *A tool that is not on a recorded menu*: the call fails, because the check is
      certain.
    - *A call whose input lists no tools, while ``require_tool_menu`` is on*: the call is
      skipped, because there is no menu to check the choice against.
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
            # A judge that reads the scoring rules first tends to pass a call that had
            # nothing to choose, such as a transcription, so this question comes first.
            + "\n\nFirst decide whether the model call had anything to choose: tools on "
            "its menu, or actions that its input describes, such as replying with one of "
            "several options. If it had neither, return status not_applicable and stop."
            "\n\nYour task: Determine whether the tool selection that the model call "
            "shows was correct or incorrect based on:\n"
            "- The context in the model call's input, and in <evidence> when it is "
            "given\n"
            "- The model call's menu\n"
            "- The tool or tools chosen, or the reply when none was, in the model "
            "call's output\n\n"
            "Score 1 (correct) only when ALL of the following are true:\n"
            "- The agent chose a tool that suits the user query OR, when it was offered "
            "tools or actions, correctly used none because none were needed.\n"
            "- The tool name is on the menu of the call that chose it, when that menu is "
            "recorded.\n"
            "- The agent selected the correct number of tools for the task.\n\n"
            "The tool selection is incorrect if ANY of the following are true:\n"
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
            "separately. Return status not_applicable only when the model call was "
            "given no tools or actions to choose from, such as a call that only "
            "transcribes a document or writes a summary or a title. A model call that "
            "was offered tools or actions and replied without "
            "using any of them still made a choice: score it."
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

        # None means the input has no tools key, and () means its tool list is empty.
        menu = observation.offered_tools

        # A recorded menu makes an invented tool a set check, so the judge is not
        # needed. This runs before the skip below, so a call that was sent an empty
        # tool list but still chose a tool fails under either setting.
        invented = _chosen_but_not_offered(observation, menu)
        if invented:
            return GraderResult(
                status="scored",
                score=0.0,
                scope=label,
                reason="Chose a tool that is not on the menu this model call was "
                f"offered: {', '.join(invented)}.",
            )

        # Without a listed tool, only the judge can find the choices, by reading the
        # call's instructions. The default asks for at least one listed tool, because
        # only then can the choice be checked against what the call was really offered.
        # An empty list counts as no list, because some apps send one on every call and
        # offer their real choices through structured output.
        if self.args.require_tool_menu and not menu:
            return GraderResult(status="skipped", scope=label, reason=_NO_TOOLS_LISTED)

        input_missing = observation.input in (None, "", {}, [])
        if self.evidence_window == EvidenceWindow.SINGLE and input_missing:
            return GraderResult(
                status="skipped", scope=label, reason=_NO_INPUT_UNDER_SINGLE
            )

        return None


def _chosen_but_not_offered(
    observation: GenerationObservation, menu: tuple[OfferedTool, ...] | None
) -> list[str]:
    """The chosen tools that are not on the call's recorded menu. ``[]`` when no menu
    was recorded, because then there is nothing to check against."""
    if menu is None:
        return []
    offered = {tool.name for tool in menu}
    return [
        choice.name for choice in observation.chosen_tools if choice.name not in offered
    ]
