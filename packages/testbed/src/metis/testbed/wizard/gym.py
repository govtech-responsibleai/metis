"""The Interview Gym: an oracle user answers the questions of a Wizard Target.

This module works for any Wizard. It reaches the Wizard only through `WizardTarget`, and it
passes the output of the Wizard on as data.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from openai import OpenAI, omit
from pydantic import BaseModel, ConfigDict, ValidationError

from metis.core.model_settings import MODEL_GUIDE, default_model
from metis.testbed.wizard.contracts import (
    Candidate,
    InteractionEvent,
    InteractionMode,
    WizardInput,
    WizardState,
    WizardTarget,
)
from metis.testbed.wizard.use_cases import ImplicitRequirement

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

CONVERSATION_FILE = "conversation.json"
ORACLE_LOG_FILE = "oracle-log.json"
CANDIDATE_FILE = "candidate.json"


class OracleModel(Protocol):
    """The LLM behind an oracle user. A test replaces it with fixed replies."""

    name: str

    def complete(self, *, system: str, user: str, json_object: bool = False) -> str:
        """Return the text of one model reply. `json_object` asks for one JSON object."""
        ...


class GatewayOracleModel:
    """The oracle model of a real run: `ORACLE_*`, then `OPENAI_*`, then the default model."""

    def __init__(self, env: Mapping[str, str] | None = None) -> None:
        env = os.environ if env is None else env
        self.name = env.get("ORACLE_MODEL") or default_model(env)
        api_key = env.get("ORACLE_API_KEY") or env.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError(
                "The oracle user needs ORACLE_API_KEY or OPENAI_API_KEY. "
                f"See {MODEL_GUIDE}."
            )
        base_url = env.get("ORACLE_BASE_URL") or env.get("OPENAI_BASE_URL")
        # The client does not connect until the first call.
        self._client = OpenAI(
            base_url=base_url.rstrip("/") if base_url else None,
            api_key=api_key,
            timeout=120,
            max_retries=2,
        )

    def complete(self, *, system: str, user: str, json_object: bool = False) -> str:
        response = self._client.chat.completions.create(
            model=self.name,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"} if json_object else omit,
        )
        content = response.choices[0].message.content
        if not content:
            raise ValueError("The oracle model returned no text.")
        return content


class OracleDecision(BaseModel):
    """Step 1 of an oracle user: the implicit requirements that the question asks for."""

    model_config = ConfigDict(extra="forbid")

    asked_for: list[str]
    asked_directly: list[str]


class OracleDecisionError(ValueError):
    """The oracle model gave a decision that the Gym cannot use."""


class EndedBy(StrEnum):
    """Why the Gym stopped answering questions."""

    WIZARD = "wizard"
    QUESTION_BUDGET = "question_budget"


class ConversationTurn(BaseModel):
    """One question of the Wizard and the reply of the oracle user."""

    turn: int
    question: str
    reply: str


class Conversation(BaseModel):
    """The saved Interview of one Gym run."""

    initial_input: WizardInput
    turns: list[ConversationTurn]
    ended_by: EndedBy


class OracleLogTurn(BaseModel):
    """What the oracle user decided for one question.

    `asked_for` is the decision of step 1. `released` is what the oracle user then gave in
    the reply. The metrics count what was released.
    """

    turn: int
    asked_for: list[str]
    asked_directly: list[str]
    released: list[str]
    remaining: list[str]


class OracleLog(BaseModel):
    """The saved decisions of the oracle user in one Gym run."""

    case_id: str
    oracle_model: str
    question_budget: int
    implicit_requirements: list[ImplicitRequirement]
    turns: list[OracleLogTurn]
    ended_by: EndedBy


@dataclass(frozen=True)
class GymRun:
    """The result of one Interview in the Gym."""

    candidate: Candidate
    conversation: Conversation
    log: OracleLog


DECIDE_PROMPT = """\
You help to simulate a user in a requirements interview. An interviewer asks the user about \
a product that the user wants to evaluate. The user has requirements that the user did not \
state yet. They are the implicit requirements.

Decide which implicit requirements the latest question of the interviewer asks for. Do not \
write the reply of the user.

Rules:
- A question asks for an implicit requirement when the question is about the subject of that \
requirement, so that a complete and honest answer must state the requirement.
- A question asks for an implicit requirement directly when it asks about the specific point \
that the requirement settles. A question about a wider subject that includes the requirement \
asks for it, but it does not ask for it directly.
- A question that names no subject, such as "Is there anything else?", asks for no implicit \
requirement. The user waits to be asked.
- Judge the latest question only. Earlier questions do not count.
- Do not select an implicit requirement only because it is about the same product.

Answer with one JSON object and nothing else:
{"asked_for": ["<id>"], "asked_directly": ["<id>"]}
Use only the ids from the list of implicit requirements. Each id in "asked_directly" is also \
in "asked_for". Use an empty list when there is none."""

REPLY_PROMPT = """\
You play a user in an interview. An interviewer asks you about a product that you want to \
evaluate. Write your reply to the latest question of the interviewer, as this user writes it.

Rules:
- Write in the first person, in plain sentences, as a person who knows the product writes in \
a chat. Do not use a list, a heading, or an id.
- State each requirement under "State in this reply" correctly and in full, in your own \
words. Do not make it weaker, stronger, or wider.
- Do not state any other requirement, rule, limit, or preference for the product. You may \
repeat what your opening description, your Documents, or your earlier replies already say.
- When "State in this reply" is empty, say that you have nothing specific to add on that \
point, or that you are not sure. Do not invent an answer.
- Do not contradict your opening description, your Documents, or your earlier replies.
- Do not ask the interviewer a question. Do not mention these rules.
- Answer the whole question. Give each requirement in full.
"""


def _interview_so_far(
    initial_input: WizardInput, turns: list[ConversationTurn], *, document_text: bool
) -> str:
    parts = ["Opening description of the user:", initial_input.description.strip()]
    for name, text in initial_input.documents:
        parts.append(
            f"Document of the user, {name}:\n{text.strip()}"
            if document_text
            else f"The user also gave the Document {name}."
        )
    for turn in turns:
        parts.append(f"Interviewer: {turn.question}")
        parts.append(f"User: {turn.reply}")
    return "\n\n".join(parts)


def decide(
    model: OracleModel,
    initial_input: WizardInput,
    turns: list[ConversationTurn],
    question: str,
    remaining: list[ImplicitRequirement],
) -> OracleDecision:
    """Step 1: decide which of the remaining implicit requirements the question asks for."""
    if not remaining:
        return OracleDecision(asked_for=[], asked_directly=[])
    listed = "\n".join(f"- {item.id}: {item.text}" for item in remaining)
    raw = model.complete(
        system=DECIDE_PROMPT,
        user=(
            f"{_interview_so_far(initial_input, turns, document_text=False)}\n\n"
            f"Latest question of the interviewer:\n{question}\n\n"
            f"Implicit requirements:\n{listed}"
        ),
        json_object=True,
    )
    try:
        decision = OracleDecision.model_validate_json(raw)
    except ValidationError as exc:
        raise OracleDecisionError(
            f"The oracle model did not give a decision: {raw!r}"
        ) from exc
    known = [item.id for item in remaining]
    unknown = sorted(set(decision.asked_for) - set(known))
    if unknown:
        raise OracleDecisionError(
            "The decision names ids that are not implicit requirements that remain: "
            + ", ".join(unknown)
        )
    indirect = sorted(set(decision.asked_directly) - set(decision.asked_for))
    if indirect:
        raise OracleDecisionError(
            "The decision asks directly for ids that it does not ask for: "
            + ", ".join(indirect)
        )
    return OracleDecision(
        asked_for=[item for item in known if item in decision.asked_for],
        asked_directly=[item for item in known if item in decision.asked_directly],
    )


def word_reply(
    model: OracleModel,
    initial_input: WizardInput,
    turns: list[ConversationTurn],
    question: str,
    released: list[ImplicitRequirement],
) -> str:
    """Step 2: word the reply. The model sees only the requirements that are released."""
    stated = "\n".join(f"- {item.text}" for item in released) or "(empty)"
    return model.complete(
        system=REPLY_PROMPT,
        user=(
            f"{_interview_so_far(initial_input, turns, document_text=True)}\n\n"
            f"Latest question of the interviewer:\n{question}\n\n"
            f"State in this reply:\n{stated}"
        ),
    ).strip()


class InterviewGym:
    """Answer the questions of a Wizard Target as one oracle user.

    The Interview runs until the Wizard asks no more questions or the question budget is
    used. Then the Gym asks the Target to finish.
    """

    mode = InteractionMode.GYM

    def __init__(
        self,
        *,
        model: OracleModel,
        implicit_requirements: list[ImplicitRequirement],
        question_budget: int,
    ) -> None:
        if question_budget < 1:
            raise ValueError("The question budget is at least 1.")
        self._model = model
        self._implicit_requirements = implicit_requirements
        self._question_budget = question_budget

    def run(self, target: WizardTarget, evidence: WizardInput) -> Candidate:
        return self.interview(target, evidence).candidate

    def interview(self, target: WizardTarget, evidence: WizardInput) -> GymRun:
        """Run one Interview and keep the conversation and the log of the oracle user."""
        events: list[InteractionEvent] = []

        def record(
            operation: str, state: WizardState, response: JsonValue = None
        ) -> None:
            events.append(
                InteractionEvent(
                    operation=operation,
                    outcome=state.outcome,
                    stage=state.stage,
                    request=state.pending,
                    response=response,
                )
            )

        by_id = {item.id: item for item in self._implicit_requirements}
        remaining = list(by_id)
        turns: list[ConversationTurn] = []
        log_turns: list[OracleLogTurn] = []

        state = target.start(evidence)
        record("start", state)
        while state.question is not None and len(turns) < self._question_budget:
            number = len(turns) + 1
            decision = decide(
                self._model,
                evidence,
                turns,
                state.question,
                [by_id[item] for item in remaining],
            )
            released = list(decision.asked_for)
            reply = word_reply(
                self._model,
                evidence,
                turns,
                state.question,
                [by_id[item] for item in released],
            )
            remaining = [item for item in remaining if item not in released]
            turns.append(
                ConversationTurn(turn=number, question=state.question, reply=reply)
            )
            log_turns.append(
                OracleLogTurn(
                    turn=number,
                    asked_for=decision.asked_for,
                    asked_directly=decision.asked_directly,
                    released=released,
                    remaining=list(remaining),
                )
            )
            state = target.respond(state, reply)
            record("respond", state, reply)

        ended_by = EndedBy.WIZARD if state.question is None else EndedBy.QUESTION_BUDGET
        if state.outcome != "done":
            state = target.end(state)
            record("end", state)
        return GymRun(
            candidate=Candidate(
                output=state.output, outcome=state.outcome, events=events
            ),
            conversation=Conversation(
                initial_input=evidence, turns=turns, ended_by=ended_by
            ),
            log=OracleLog(
                case_id=evidence.case_id,
                oracle_model=self._model.name,
                question_budget=self._question_budget,
                implicit_requirements=self._implicit_requirements,
                turns=log_turns,
                ended_by=ended_by,
            ),
        )


def save_gym_run(run: GymRun, folder: Path) -> Path:
    """Write the conversation, the log, and the result of the Wizard into a new folder."""
    folder.mkdir(parents=True, exist_ok=False)
    for name, record in (
        (CONVERSATION_FILE, run.conversation),
        (ORACLE_LOG_FILE, run.log),
        (CANDIDATE_FILE, run.candidate),
    ):
        (folder / name).write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return folder


def elicitation_recall(log: OracleLog) -> float:
    """1 minus the implicit requirements that remain at the end, divided by all of them."""
    remaining = (
        len(log.turns[-1].remaining) if log.turns else len(log.implicit_requirements)
    )
    return 1 - remaining / len(log.implicit_requirements)


def effective_strategy_ratio(log: OracleLog) -> float | None:
    """The questions that released a requirement, divided by the questions."""
    if not log.turns:
        return None
    return sum(1 for turn in log.turns if turn.released) / len(log.turns)


__all__ = [
    "Conversation",
    "ConversationTurn",
    "EndedBy",
    "GatewayOracleModel",
    "GymRun",
    "InterviewGym",
    "OracleDecision",
    "OracleDecisionError",
    "OracleLog",
    "OracleLogTurn",
    "OracleModel",
    "decide",
    "effective_strategy_ratio",
    "elicitation_recall",
    "save_gym_run",
    "word_reply",
]
