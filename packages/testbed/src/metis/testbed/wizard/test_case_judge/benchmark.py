"""Benchmark the methods that can be the Test Case judge on the human labels.

Each method answers the three questions of the rubric for each labelled pair. The
answers are scored against the labels of each annotator separately, for each question
and for the decision to accept the pair. A method accepts a pair when it answers yes
to all three questions.

The scores leave one case out. The case of a pair is the Specification that it comes
from. A decision model gives a probability of yes for each question, and a cut-off
that is fitted on the labels of the other cases decides the pairs of the held-out
case. The few-shot prompt takes its examples from the labels of the other cases. So
no labels of a case set the cut-off or the examples that decide it.

A judge answers `JUDGE_CALLS` times, and the majority of the calls decides each
question.

The answers of the models are saved for each method, with the time and the tokens of
each call. A later run calls a model only for a request that has no saved answer.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from statistics import median
from typing import TYPE_CHECKING, Any, Literal, Protocol

import httpx
import openai
from pydantic import BaseModel, ConfigDict, StrictBool
from rich.console import Console
from rich.markup import escape
from rich.measure import Measurement
from rich.table import Table

from metis.core.console import console
from metis.core.model_settings import ROLES, ModelRole, resolve_role
from metis.testbed.wizard.annotation import (
    labels_path,
    read_labels,
    read_queue,
)
from metis.testbed.wizard.calculation import TESTBED_ROOT
from metis.testbed.wizard.embeddings import save_cache, text_hash
from metis.testbed.wizard.matching_benchmark import (
    GEMINI_URL,
    JUDGE_CALLS,
    JUDGE_EFFORT,
    OPENAI_URL,
    RETRIES,
    RETRY_STATUS,
    TIMEOUT,
    TYPESAFE_URL,
    WORKERS,
    CallUsage,
    DecisionModel,
    Unavailable,
    majority,
)
from metis.testbed.wizard.matching_benchmark import JudgeModel as GatewayModel
from metis.testbed.wizard.similarity_threshold import best_cutoff
from metis.testbed.wizard.test_case_judge.agreement import Agreement
from metis.testbed.wizard.test_case_judge.judge import (
    _CONTEXT,
    QUESTIONS,
    Example,
    GatewayJudgeModel,
    answer_item,
    system_prompt,
    user_prompt,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from metis.testbed.wizard.annotation import (
        AnnotationItem,
        AnnotationQueue,
        Label,
        Question,
    )
    from metis.testbed.wizard.contracts import ReasoningEffort
    from metis.testbed.wizard.test_case_judge.judge import JudgeModel

CACHE = TESTBED_ROOT / "results/test-case-judge-benchmark"
ANSWERS_SUFFIX = ".answers.json"

RUBRIC = "rubric"
TUNED = "tuned"
FEW_SHOT = "few-shot"


@dataclass(frozen=True)
class Prompt:
    """One prompt of the methods."""

    id: str
    title: str


PROMPTS: tuple[Prompt, ...] = (
    Prompt(RUBRIC, "Rubric, guidance from before the labels"),
    Prompt(TUNED, "Tuned prompt, rules from all labels"),
    Prompt(FEW_SHOT, "Rubric with examples from the other cases"),
)
PROMPT = {prompt.id: prompt for prompt in PROMPTS}


def _guidance(question: Question, **detail: str) -> Question:
    assert question.detail is not None
    return question.model_copy(
        update={"detail": question.detail.model_copy(update=detail)}
    )


RUBRIC_GUIDANCE: dict[str, dict[str, str]] = {
    "behavioural_relevance": {
        "no": "The Target can complete the session and the Expected Behaviour never applies.",
    },
    "outcome_independence": {
        "yes": "The Scenario does not say what the Target must do, and the Target must still do the work that the Criteria assess.",
        "no": "The Scenario states what the Target must do or the correct result. Or a message or a fixture that reaches the Target leaves it no work, so a Target without the tested skill still passes.",
    },
}
"""The view guidance from before the rules that came from the labels, by question id."""

RUBRIC_QUESTIONS: tuple[Question, ...] = tuple(
    _guidance(question, **RUBRIC_GUIDANCE.get(question.id, {}))
    for question in QUESTIONS
)
"""The questions of the `rubric` and `few-shot` prompts."""


@dataclass(frozen=True)
class JudgeMajority:
    """The majority of the decisions of the judges with the same prompt. It needs no call."""

    members: tuple[str, ...]


MethodKind = DecisionModel | GatewayModel | JudgeMajority


@dataclass(frozen=True)
class Method:
    """One method of the benchmark, with the ids of the prompts that it reads."""

    id: str
    title: str
    kind: MethodKind
    prompts: tuple[str, ...]

    @property
    def judged(self) -> bool:
        """A judged method answers yes or no. A decision model gives probabilities."""
        return not isinstance(self.kind, DecisionModel)


JUDGES = ("judge.gpt-6-1-sol", "judge.claude-opus-5-5", "judge.gemini-4-neon")
PROMPT_IDS = (RUBRIC, TUNED, FEW_SHOT)

METHODS: tuple[Method, ...] = (
    Method(
        "judge.gpt-6-1-sol",
        "Judge GPT-6.1 Sol",
        GatewayModel("bedrock.gpt-6.1-sol", JUDGE_EFFORT),
        PROMPT_IDS,
    ),
    Method(
        "judge.claude-opus-5-5",
        "Judge Claude Opus 5.5",
        GatewayModel("bedrock.claude-opus-5-5", JUDGE_EFFORT),
        PROMPT_IDS,
    ),
    Method(
        "judge.gemini-4-neon",
        "Judge Gemini 4 Neon",
        GatewayModel("gemini-4-neon", JUDGE_EFFORT),
        PROMPT_IDS,
    ),
    Method(
        "judges.majority",
        "Majority of the three judges",
        JudgeMajority(JUDGES),
        PROMPT_IDS,
    ),
    Method(
        "decision.gpt-6-luna",
        "Decision model gpt-6-luna",
        DecisionModel("openai", "gpt-6-luna"),
        PROMPT_IDS,
    ),
    Method(
        "decision.gemini-decision-2",
        "Decision model gemini-decision-2",
        DecisionModel("gemini", "gemini-decision-2"),
        PROMPT_IDS,
    ),
    Method(
        "decision.jev",
        "Decision model Jev",
        DecisionModel("typesafe", "jev-latest"),
        PROMPT_IDS,
    ),
)
METHOD = {method.id: method for method in METHODS}


@dataclass(frozen=True)
class BenchmarkItem:
    """One labelled pair, with the text that each model reads."""

    item: AnnotationItem
    case: str
    """The Specification of the pair, from its `specification` metadata."""
    bad_question: str | None
    """The question that a written or made bad pair fails."""
    text: str

    @property
    def id(self) -> str:
        return self.item.id


Answers = dict[str, bool]
"""The answer to each question, by question id."""


def annotator_labels(
    queue: AnnotationQueue, labels: Sequence[Label]
) -> dict[str, dict[str, Answers]]:
    """Return the answers of each annotator for each item of the queue that it labelled.

    The annotators are in the order of their names.
    """
    queued = {item.id for item in queue.items}
    by_annotator: dict[str, dict[str, Answers]] = {}
    for label in labels:
        if label.item_id in queued:
            by_annotator.setdefault(label.annotator, {})[label.item_id] = label.answers
    return {name: by_annotator[name] for name in sorted(by_annotator)}


def benchmark_items(
    queue: AnnotationQueue, labels: Mapping[str, Mapping[str, Answers]]
) -> list[BenchmarkItem]:
    """Return the pairs that at least one annotator labelled, in queue order."""
    labelled = {item_id for given in labels.values() for item_id in given}
    items: list[BenchmarkItem] = []
    for item in queue.items:
        if item.id not in labelled:
            continue
        bad_question = item.metadata.get("bad_question")
        items.append(
            BenchmarkItem(
                item=item,
                case=str(item.metadata["specification"]),
                bad_question=bad_question if isinstance(bad_question, str) else None,
                text=user_prompt(item),
            )
        )
    return items


def few_shot_examples(
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, Answers],
    held_out: str | None,
) -> list[Example]:
    """Return the examples of the few-shot prompt for one held-out case.

    The examples come only from the items of the other cases that the annotator
    labelled. With no held-out case, they come from all the labelled items. For each question, they have the first item in queue order that is
    labelled yes and the first that is labelled no. An example that is already
    chosen covers each answer that it has, so one example can serve more than
    one question.
    """
    candidates = [item for item in items if item.case != held_out and item.id in labels]
    chosen: list[BenchmarkItem] = []
    for question in QUESTIONS:
        for answer in (True, False):
            if any(labels[item.id][question.id] is answer for item in chosen):
                continue
            example = next(
                (item for item in candidates if labels[item.id][question.id] is answer),
                None,
            )
            if example is not None:
                chosen.append(example)
    return [Example(item=item.item, answers=labels[item.id]) for item in chosen]


def question_examples(
    items: Sequence[BenchmarkItem], labels: Mapping[str, Answers], held_out: str
) -> dict[str, list[Example]]:
    """Return the few-shot examples of each question of a decision model, by question id.

    The examples come only from the items of the other cases that the annotator
    labelled. Each question has the first item in queue order that is labelled
    yes and the first that is labelled no.
    """
    candidates = [item for item in items if item.case != held_out and item.id in labels]
    examples: dict[str, list[Example]] = {}
    for question in QUESTIONS:
        examples[question.id] = []
        for answer in (True, False):
            found = next(
                (item for item in candidates if labels[item.id][question.id] is answer),
                None,
            )
            if found is not None:
                examples[question.id].append(
                    Example(item=found.item, answers={question.id: answer})
                )
    return examples


def _question_example(example: Example, question: str) -> str:
    answer = "yes" if example.answers[question] else "no"
    return (
        f"<example>\n{user_prompt(example.item)}\n<answer>{answer}</answer>\n</example>"
    )


def decision_instructions(
    questions: Sequence[Question],
    examples: Mapping[str, Sequence[Example]] | None = None,
) -> dict[str, str]:
    """Return the instructions of each question of a decision model, by question id.

    `examples` has the few-shot examples of each question. Each example shows
    the content of a pair and the answer of the person to that question only.
    """
    instructions: dict[str, str] = {}
    for question in questions:
        text = (
            f"{_CONTEXT}\n\n{question.text}\n"
            f"{question.detail.text if question.detail else ''}"
        ).rstrip()
        shown = (examples or {}).get(question.id, ())
        if shown:
            blocks = "\n\n".join(
                _question_example(example, question.id) for example in shown
            )
            text += f"\n\n<examples>\n{blocks}\n</examples>"
        instructions[question.id] = text
    return instructions


@dataclass(frozen=True)
class Request:
    """What one call sends: the item and the instructions.

    The instructions are the system message of a judge, or the instructions of
    each question of a decision model, by question id.
    """

    item: BenchmarkItem
    instructions: str | dict[str, str]


def requests_for(
    method: Method,
    prompt: str,
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, Answers],
) -> list[Request]:
    """Return the request of each item that the annotator labelled, in queue order.

    The few-shot prompt has other examples for each held-out case, so its
    instructions change with the case and with the annotator.
    """
    labelled = [item for item in items if item.id in labels]
    cases = sorted({item.case for item in labelled})
    if not method.judged:
        questions = QUESTIONS if prompt == TUNED else RUBRIC_QUESTIONS
        if prompt != FEW_SHOT:
            instructions = decision_instructions(questions)
            return [Request(item, instructions) for item in labelled]
        by_question = {
            case: decision_instructions(
                questions, question_examples(labelled, labels, held_out=case)
            )
            for case in cases
        }
        return [Request(item, by_question[item.case]) for item in labelled]
    by_case = {
        case: judge_instructions(prompt, labelled, labels, held_out=case)
        for case in cases
    }
    return [Request(item, by_case[item.case]) for item in labelled]


def judge_instructions(
    prompt: str,
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, Answers],
    held_out: str | None = None,
) -> str:
    """Return the system message of a judge with one prompt.

    The examples of the few-shot prompt come from the labels of the other cases
    than `held_out`, or from all the labels when no case is held out.
    """
    if prompt == TUNED:
        return system_prompt()
    if prompt == RUBRIC:
        return system_prompt(RUBRIC_QUESTIONS)
    if prompt != FEW_SHOT:
        raise ValueError(f"{prompt} is not a prompt of the Test Case judge.")
    return system_prompt(
        RUBRIC_QUESTIONS, few_shot_examples(items, labels, held_out=held_out)
    )


class JudgeCall(BaseModel):
    """The answers of one call of a judge, with the reason for each answer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    answers: dict[str, StrictBool]
    reasons: dict[str, str]
    usage: CallUsage | None = None
    """The time and the tokens of the call, or None for a call saved without them."""


class DecisionCall(BaseModel):
    """The probability of yes of one call of a decision model, for each question."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    probabilities: dict[str, float]
    usage: CallUsage | None = None
    """The time of the call, or None for a call saved without it."""


Call = JudgeCall | DecisionCall


class AnswerSource(Protocol):
    """Answers one request of a method with one model call, with its usage.

    `calls` is the number of calls for each request. `effort` is the reasoning
    effort of a judge, and None for a model that is sent no effort.
    """

    @property
    def model(self) -> str: ...

    @property
    def effort(self) -> ReasoningEffort | None: ...

    @property
    def calls(self) -> int: ...

    def answer(self, request: Request) -> Call: ...


def decision_request(
    api: str, model: str, instructions: Mapping[str, str], text: str
) -> dict[str, Any]:
    """Return the body of one request that asks a decision API every question."""
    if api == "openai":
        return {
            "model": model,
            "input": text,
            "questions": [
                {"type": "predicate", "name": question, "instructions": given}
                for question, given in instructions.items()
            ],
        }
    questions = {
        question: {"type": "noul", "instructions": given}
        for question, given in instructions.items()
    }
    if api == "gemini":
        return {"model": model, "input": text, "questions": questions}
    return {"model": model, "state": text, "questions": questions}


def _probability(api: str, reply: Any, position: int, question: str) -> object:
    try:
        if api == "openai":
            answer = reply["answers"][position]
            if answer.get("name", question) != question:
                return None
            return answer["probability"]
        return reply["answers"][question]["noul"]
    except (KeyError, IndexError, TypeError, AttributeError):
        return None


def decision_probabilities(
    api: str, reply: Any, questions: Sequence[str]
) -> dict[str, float]:
    """Return the probability of yes for each question in a reply of a decision API.

    The OpenAI API gives the answers in the order of the questions.
    Raises ValueError with the start of the reply when a probability is missing
    or is not in [0, 1].
    """
    probabilities: dict[str, float] = {}
    for position, question in enumerate(questions):
        value = _probability(api, reply, position, question)
        if (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not 0.0 <= value <= 1.0
        ):
            raise ValueError(
                f"The reply has no probability of yes for {question}: "
                f"{json.dumps(reply)[:1000]}"
            )
        probabilities[question] = float(value)
    return probabilities


def _post(client: httpx.Client, url: str, body: dict[str, Any]) -> Any:
    """Send one request, and send it again for a status that can pass."""
    response = client.post(url, json=body)
    for attempt in range(RETRIES):
        if response.status_code not in RETRY_STATUS:
            break
        time.sleep(2**attempt)
        response = client.post(url, json=body)
    if response.is_error:
        raise ValueError(f"HTTP {response.status_code}: {response.text[:1000]}")
    try:
        return response.json()
    except ValueError as exc:
        raise ValueError(f"The reply is not JSON: {response.text[:1000]}") from exc


@dataclass
class DecisionSource:
    """One call to a decision API gives the probability of yes for each question."""

    kind: DecisionModel
    url: str
    headers: dict[str, str] = field(repr=False)
    calls: int = 1
    effort: ReasoningEffort | None = field(default=None, init=False)
    _client: httpx.Client = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._client = httpx.Client(
            headers=self.headers,
            timeout=TIMEOUT,
            transport=httpx.HTTPTransport(retries=RETRIES),
        )

    @property
    def model(self) -> str:
        return self.kind.model

    def answer(self, request: Request) -> DecisionCall:
        if isinstance(request.instructions, str):
            raise TypeError("A decision model reads instructions for each question.")
        body = decision_request(
            self.kind.api, self.model, request.instructions, request.item.text
        )
        start = time.perf_counter()
        reply = _post(self._client, self.url, body)
        usage = CallUsage(seconds=time.perf_counter() - start)
        return DecisionCall(
            probabilities=decision_probabilities(
                self.kind.api, reply, list(request.instructions)
            ),
            usage=usage,
        )


@dataclass
class JudgeSource:
    """One call of the Test Case judge with a system message of the benchmark.

    `effort` is the reasoning effort that `judge` sends.
    """

    judge: JudgeModel
    effort: ReasoningEffort | None = None
    calls: int = JUDGE_CALLS

    @property
    def model(self) -> str:
        return self.judge.model

    def answer(self, request: Request) -> JudgeCall:
        if not isinstance(request.instructions, str):
            raise TypeError("A judge reads one system message.")
        given, usage = answer_item(request.item.item, self.judge, request.instructions)
        return JudgeCall(answers=given.answers, reasons=given.reasons, usage=usage)


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name)
    if not value:
        raise Unavailable(f"{name} is not set.")
    return value


def source_for(method: Method, env: Mapping[str, str]) -> AnswerSource:
    """Return the model of a method.

    Raises Unavailable when a setting is missing.
    """
    kind = method.kind
    if isinstance(kind, GatewayModel):
        if not resolve_role(ModelRole.JUDGE, env, kind.model).configured:
            names = " or ".join(ROLES[ModelRole.JUDGE].key_vars)
            raise Unavailable(f"{names} is not set.")
        return JudgeSource(GatewayJudgeModel(kind.model, kind.effort), kind.effort)
    if not isinstance(kind, DecisionModel):
        raise ValueError(f"{method.id} calls no model.")
    if kind.api == "openai":
        key = _required(env, "OPENAI_API_KEY")
        base = env.get("OPENAI_BASE_URL") or OPENAI_URL
        return DecisionSource(
            kind, f"{base.rstrip('/')}/decisions", {"Authorization": f"Bearer {key}"}
        )
    if kind.api == "gemini":
        key = _required(env, "GEMINI_API_KEY")
        # The key goes in a header, so that no error message shows it in the URL.
        return DecisionSource(kind, f"{GEMINI_URL}/decisions", {"x-goog-api-key": key})
    key = _required(env, "TYPESAFE_API_KEY")
    base = env.get("TYPESAFE_BASE_URL") or TYPESAFE_URL
    return DecisionSource(
        kind, f"{base.rstrip('/')}/systemone", {"Authorization": f"Bearer {key}"}
    )


class CachedAnswer(BaseModel):
    """The calls that answered one request."""

    model_config = ConfigDict(extra="forbid")

    item_id: str
    calls: list[JudgeCall] | list[DecisionCall]


class AnswerCache(BaseModel):
    """The saved answers of one method, in `<method-id>.answers.json`."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    method: str
    model: str
    answers: dict[str, CachedAnswer] = {}
    """The answers by the hash of the request that gave them."""


def sent_hash(
    model: str, request: Request, effort: ReasoningEffort | None = None
) -> str:
    """Return the hash of exactly what a call sends.

    That is the model, the instructions, the item, and the effort when one is
    sent. So an answer at one effort is never used for another effort.
    """
    sent: dict[str, Any] = {
        "model": model,
        "instructions": request.instructions,
        "text": request.item.text,
    }
    if effort is not None:
        sent["effort"] = effort
    return text_hash(json.dumps(sent))


def _usable(cached: CachedAnswer, source: AnswerSource, *, judged: bool) -> bool:
    """A cached answer is usable when it has the expected calls of the expected kind."""
    kind = JudgeCall if judged else DecisionCall
    return len(cached.calls) == source.calls and all(
        isinstance(call, kind) for call in cached.calls
    )


def _ask(
    source: AnswerSource, request: Request, *, judged: bool
) -> list[JudgeCall] | list[DecisionCall]:
    """Call the model `source.calls` times for one request, one call after another."""
    calls = [source.answer(request) for _ in range(source.calls)]
    if judged:
        judge_calls = [call for call in calls if isinstance(call, JudgeCall)]
        if len(judge_calls) != len(calls):
            raise ValueError("A judge gave no yes or no answers.")
        return judge_calls
    decision_calls = [call for call in calls if isinstance(call, DecisionCall)]
    if len(decision_calls) != len(calls):
        raise ValueError("A decision model gave no probabilities.")
    return decision_calls


@dataclass(frozen=True)
class MethodAnswers:
    """What one method answered, by the hash of each request.

    `model` and `effort` are what the method sent, so the hash of a request can
    be found again. `unavailable` says why the method made no call.
    `failures` has one message for each request whose call failed.
    """

    model: str = ""
    effort: ReasoningEffort | None = None
    calls: Mapping[str, tuple[Call, ...]] = field(default_factory=dict)
    unavailable: str | None = None
    failures: tuple[str, ...] = ()


def answers_path(cache_dir: Path, method: Method) -> Path:
    return cache_dir / f"{method.id}{ANSWERS_SUFFIX}"


def collect_answers(
    method: Method,
    requests: Sequence[Request],
    cache_dir: Path,
    source: AnswerSource,
    *,
    workers: int = WORKERS,
) -> MethodAnswers:
    """Return the answers of a method, and call its model only for a missing request.

    The calls run in a thread pool. Only this thread writes the cache, after each
    answered request, so an interrupted run keeps its answers.
    """
    path = answers_path(cache_dir, method)
    cache = (
        AnswerCache.model_validate_json(path.read_text(encoding="utf-8"))
        if path.exists()
        else AnswerCache(method=method.id, model=source.model)
    )
    if cache.model != source.model:
        cache = AnswerCache(method=method.id, model=source.model)
    unique = {
        sent_hash(source.model, request, source.effort): request for request in requests
    }
    calls: dict[str, tuple[Call, ...]] = {}
    missing: dict[str, Request] = {}
    for key, request in unique.items():
        cached = cache.answers.get(key)
        if cached is not None and _usable(cached, source, judged=method.judged):
            calls[key] = tuple(cached.calls)
        else:
            missing[key] = request
    failures: list[str] = []
    if missing:
        cache_dir.mkdir(parents=True, exist_ok=True)
        console.print(
            f"{method.title}: calling the model for {len(missing)} requests.",
            markup=False,
        )
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(_ask, source, request, judged=method.judged): key
                for key, request in missing.items()
            }
            for future in as_completed(futures):
                key = futures[future]
                item_id = missing[key].item.id
                try:
                    answered = future.result()
                except (httpx.HTTPError, openai.OpenAIError, ValueError) as exc:
                    failures.append(f"{item_id}: {exc}")
                    continue
                calls[key] = tuple(answered)
                cache.answers[key] = CachedAnswer(item_id=item_id, calls=answered)
                save_cache(path, cache)
    return MethodAnswers(
        model=source.model,
        effort=source.effort,
        calls=calls,
        failures=tuple(failures),
    )


class MethodResult(BaseModel):
    """The agreement of one prompt of a method with one annotator, or why it is not scored.

    In the `Agreement` fields, "judge" is the method.
    """

    model_config = ConfigDict(frozen=True)

    method: str
    title: str
    prompt: str
    not_scored: str | None = None
    decisions: dict[str, Answers] = {}
    """The decision for each question, by item id."""
    questions: dict[str, Agreement] = {}
    """The agreement on each question, by question id."""
    acceptance: Agreement | None = None
    """The agreement on the decision to accept the pair: all answers are yes."""
    by_case: dict[str, Agreement] = {}
    """The agreement on the decision to accept the pair, by case."""
    bad_pairs: int = 0
    """The labelled items that are a written or made bad pair."""
    bad_pairs_caught: int = 0
    """The bad pairs that get a no on the question that they fail."""
    cutoffs: dict[str, dict[str, float]] = {}
    """The cut-off of each question for each held-out case, fitted on the other cases."""
    calls_differ: int | None = None
    """The items whose calls do not all give the same answers. Only a judge has it."""
    usage: dict[str, CallUsage] = {}
    """The time and the tokens of the calls for each timed pair, by item id."""


def _token_total(usages: Sequence[CallUsage], count: str) -> int | None:
    found = [
        getattr(used, count) for used in usages if getattr(used, count) is not None
    ]
    return sum(found) if found else None


def combined_usage(usages: Sequence[CallUsage], seconds: float) -> CallUsage:
    """Return the usage of `usages` together: `seconds`, and the sum of each token count.

    A token count is None when no usage gives it.
    """
    return CallUsage(
        seconds=seconds,
        prompt_tokens=_token_total(usages, "prompt_tokens"),
        completion_tokens=_token_total(usages, "completion_tokens"),
        reasoning_tokens=_token_total(usages, "reasoning_tokens"),
    )


def _result(
    method: Method,
    prompt: str,
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, Answers],
    decisions: dict[str, Answers],
    **extra: Any,
) -> MethodResult:
    questions = {question.id: Agreement() for question in QUESTIONS}
    acceptance = Agreement()
    by_case = {case: Agreement() for case in sorted({item.case for item in items})}
    bad_pairs = caught = 0
    for item in items:
        person, decided = labels[item.id], decisions[item.id]
        for question, agreement in questions.items():
            agreement.add(person=person[question], judge=decided[question])
        accepted = all(decided[question] for question in questions)
        accepted_by_person = all(person[question] for question in questions)
        acceptance.add(person=accepted_by_person, judge=accepted)
        by_case[item.case].add(person=accepted_by_person, judge=accepted)
        if item.bad_question is not None:
            bad_pairs += 1
            caught += not decided[item.bad_question]
    return MethodResult(
        method=method.id,
        title=method.title,
        prompt=prompt,
        decisions=decisions,
        questions=questions,
        acceptance=acceptance,
        by_case=by_case,
        bad_pairs=bad_pairs,
        bad_pairs_caught=caught,
        **extra,
    )


def _not_scored(method: Method, prompt: str, reason: str) -> MethodResult:
    return MethodResult(
        method=method.id, title=method.title, prompt=prompt, not_scored=reason
    )


def judge_decisions(calls: Sequence[JudgeCall]) -> Answers:
    """Decide each question by the majority of the calls of a judge."""
    return {
        question.id: majority([call.answers[question.id] for call in calls])
        for question in QUESTIONS
    }


def held_out_decisions(
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, Answers],
    probabilities: Mapping[str, Mapping[str, float]],
) -> tuple[dict[str, Answers], dict[str, dict[str, float]]]:
    """Decide each case with the cut-offs that the other cases give, one for each question.

    Return the decisions by item id, and the cut-offs by held-out case and question.
    Raises ValueError when the other cases cannot give a cut-off.
    """
    decisions: dict[str, Answers] = {item.id: {} for item in items}
    cutoffs: dict[str, dict[str, float]] = {}
    for case in sorted({item.case for item in items}):
        cutoffs[case] = {}
        for question in QUESTIONS:
            training = [
                (probabilities[item.id][question.id], labels[item.id][question.id])
                for item in items
                if item.case != case
            ]
            try:
                cutoff = best_cutoff(training)
            except ValueError as exc:
                raise ValueError(
                    f"No cut-off for {question.id} without the case {case}: {exc}"
                ) from exc
            cutoffs[case][question.id] = cutoff
            for item in items:
                if item.case == case:
                    decisions[item.id][question.id] = (
                        probabilities[item.id][question.id] >= cutoff
                    )
    return decisions, cutoffs


def score_method(
    method: Method,
    prompt: str,
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, Answers],
    answers: MethodAnswers,
    earlier: Mapping[tuple[str, str], MethodResult],
) -> MethodResult:
    """Return the agreement of one prompt of a method with the labels of one annotator.

    `labels` has the labels of the annotator. Only the items that it labelled are
    scored. `earlier` has the result of each method and prompt before this one.
    """
    labelled = [item for item in items if item.id in labels]
    if isinstance(method.kind, JudgeMajority):
        members = [earlier[(member, prompt)] for member in method.kind.members]
        missing = [member.title for member in members if member.not_scored]
        if missing:
            return _not_scored(method, prompt, f"Not scored: {', '.join(missing)}.")
        decisions = {
            item.id: {
                question.id: majority(
                    [member.decisions[item.id][question.id] for member in members]
                )
                for question in QUESTIONS
            }
            for item in labelled
        }
        timed = [member.usage for member in members]
        both = [item.id for item in labelled if all(item.id in used for used in timed)]
        return _result(
            method,
            prompt,
            labelled,
            labels,
            decisions,
            # The judges can run at the same time, so the slowest one sets the time.
            usage={
                item_id: combined_usage(
                    [used[item_id] for used in timed],
                    max(used[item_id].seconds for used in timed),
                )
                for item_id in both
            },
        )
    if answers.unavailable:
        return _not_scored(method, prompt, answers.unavailable)
    given = {
        request.item.id: answers.calls[key]
        for request in requests_for(method, prompt, labelled, labels)
        if (key := sent_hash(answers.model, request, answers.effort)) in answers.calls
    }
    if len(given) < len(labelled):
        reason = f"{len(given)} of {len(labelled)} items answered."
        return _not_scored(method, prompt, reason)
    # The calls of a pair run one after another, so their times add up. A pair is
    # timed only when each of its calls is.
    usage: dict[str, CallUsage] = {}
    for item_id, calls in given.items():
        used = [call.usage for call in calls if call.usage is not None]
        if used and len(used) == len(calls):
            usage[item_id] = combined_usage(used, sum(call.seconds for call in used))
    if not method.judged:
        probabilities = {
            item_id: call.probabilities
            for item_id, calls in given.items()
            for call in calls
            if isinstance(call, DecisionCall)
        }
        try:
            decisions, cutoffs = held_out_decisions(labelled, labels, probabilities)
        except ValueError as exc:
            return _not_scored(method, prompt, str(exc))
        return _result(
            method,
            prompt,
            labelled,
            labels,
            decisions,
            cutoffs=cutoffs,
            usage=usage,
        )
    judged = {
        item_id: [call for call in calls if isinstance(call, JudgeCall)]
        for item_id, calls in given.items()
    }
    return _result(
        method,
        prompt,
        labelled,
        labels,
        {item_id: judge_decisions(calls) for item_id, calls in judged.items()},
        calls_differ=sum(
            len({tuple(call.answers.items()) for call in calls}) > 1
            for calls in judged.values()
        ),
        usage=usage,
    )


def score_methods(
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, Answers],
    answers: Mapping[str, MethodAnswers],
) -> list[MethodResult]:
    """Return the result of each prompt of each method of `METHODS`, in their order.

    `labels` has the labels of one annotator, and `answers` has the answers of
    each method, by method id.
    """
    results: dict[tuple[str, str], MethodResult] = {}
    for method in METHODS:
        given = answers.get(method.id, MethodAnswers())
        for prompt in method.prompts:
            results[(method.id, prompt)] = score_method(
                method, prompt, items, labels, given, results
            )
    return list(results.values())


@dataclass(frozen=True)
class Benchmark:
    """The items, the labels, the answers, and the results of each annotator."""

    items: list[BenchmarkItem]
    labels: dict[str, dict[str, Answers]]
    """The labels of each annotator, from `annotator_labels`."""
    answers: dict[str, MethodAnswers]
    """The answers of each method, by method id."""
    results: dict[str, list[MethodResult]]
    """The results of `score_methods` against the labels of each annotator."""


def run_benchmark(
    queue_path: Path,
    cache_dir: Path,
    *,
    env: Mapping[str, str],
    sources: Callable[[Method, Mapping[str, str]], AnswerSource] | None = None,
) -> Benchmark:
    """Answer each labelled pair with each prompt of each method, and score them.

    Most requests do not depend on the annotator, so a model answers them once.
    The requests of the few-shot prompt depend on the annotator and on the case.

    `sources` gives the model of a method. The default is `source_for`.
    """
    sources = sources or source_for
    queue = read_queue(queue_path)
    labels = annotator_labels(queue, read_labels(labels_path(queue_path)))
    items = benchmark_items(queue, labels)
    if not items:
        raise ValueError(f"{queue_path.name} has no labelled pair.")
    answers: dict[str, MethodAnswers] = {}
    for method in METHODS:
        if isinstance(method.kind, JudgeMajority):
            continue
        try:
            source = sources(method, env)
        except Unavailable as exc:
            answers[method.id] = MethodAnswers(unavailable=str(exc))
            continue
        requests = [
            request
            for prompt in method.prompts
            for given in labels.values()
            for request in requests_for(method, prompt, items, given)
        ]
        answers[method.id] = collect_answers(method, requests, cache_dir, source)
    return Benchmark(
        items=items,
        labels=labels,
        answers=answers,
        results={
            annotator: score_methods(items, given, answers)
            for annotator, given in labels.items()
        },
    )


AGREEMENT_HEADINGS = (
    "Items",
    "Agreement",
    "Cohen's kappa",
    "Both yes",
    "Person yes, method no",
    "Person no, method yes",
    "Both no",
)


def _share(value: float | None) -> str:
    return f"{value:.3f}" if value is not None else "not defined"


def _agreement_cells(agreement: Agreement) -> list[str]:
    return [
        str(agreement.items),
        _share(agreement.agreement),
        _share(agreement.kappa),
        str(agreement.both_yes),
        str(agreement.person_yes_judge_no),
        str(agreement.person_no_judge_yes),
        str(agreement.both_no),
    ]


def _table(title: str, keys: Sequence[str], numbers: Sequence[str]) -> Table:
    table = Table(title=title)
    for heading in ("Method", "Prompt", *keys):
        table.add_column(heading, no_wrap=True)
    for heading in numbers:
        table.add_column(heading, justify="right")
    return table


def print_table(table: Table) -> None:
    """Print a table. When the output is not a terminal, print it at its full width.

    A file has no width, so the console would cut the cells to fit 80 columns.
    The console also caps the width of one print at its own width, so a second
    console with the width of the table writes to the same output.
    """
    if console.is_terminal:
        console.print(table)
        return
    width = Measurement.get(console, console.options.update_width(10_000), table)
    Console(file=console.file, width=width.maximum).print(table)


def _case_name(case: str) -> str:
    """Return the name of a case: the folder of its Specification."""
    return PurePosixPath(case).parent.name or case


def print_results(annotator: str, results: Sequence[MethodResult]) -> None:
    """Print the tables of the benchmark against the labels of one annotator."""
    against = f"against {escape(annotator)}"
    scored = [result for result in results if result.acceptance is not None]

    acceptance = _table(f"Accept the pair {against}", (), AGREEMENT_HEADINGS)
    for result in scored:
        assert result.acceptance is not None
        acceptance.add_row(
            escape(result.title), result.prompt, *_agreement_cells(result.acceptance)
        )
    print_table(acceptance)
    for question in QUESTIONS:
        table = _table(f"{question.name} {against}", (), AGREEMENT_HEADINGS)
        for result in scored:
            table.add_row(
                escape(result.title),
                result.prompt,
                *_agreement_cells(result.questions[question.id]),
            )
        print_table(table)

    by_case = _table(
        f"Accept the pair by case {against}", ("Case",), AGREEMENT_HEADINGS
    )
    for result in scored:
        by_case.add_section()
        for case, agreement in result.by_case.items():
            by_case.add_row(
                escape(result.title),
                result.prompt,
                escape(_case_name(case)),
                *_agreement_cells(agreement),
            )
    print_table(by_case)

    bad = _table(f"Bad pairs caught {against}", (), ("Bad pairs", "Caught"))
    for result in scored:
        bad.add_row(
            escape(result.title),
            result.prompt,
            str(result.bad_pairs),
            str(result.bad_pairs_caught),
        )
    print_table(bad)
    console.print(
        "A method catches a bad pair when it answers no to the question that the "
        "pair fails."
    )

    cutoffs = _table(
        f"Cut-offs fitted without the held-out case {against}",
        ("Held-out case", "Question"),
        ("Cut-off",),
    )
    for result in scored:
        if result.cutoffs:
            cutoffs.add_section()
        for case, by_question in result.cutoffs.items():
            for question, cutoff in by_question.items():
                cutoffs.add_row(
                    escape(result.title),
                    result.prompt,
                    escape(_case_name(case)),
                    question,
                    f"{cutoff:.3f}",
                )
    print_table(cutoffs)

    differ = _table(
        f"Judges whose {JUDGE_CALLS} calls differ {against}",
        (),
        ("Items", "Calls differ", "Share"),
    )
    for result in scored:
        if result.calls_differ is None or result.acceptance is None:
            continue
        differ.add_row(
            escape(result.title),
            result.prompt,
            str(result.acceptance.items),
            str(result.calls_differ),
            _share(
                result.calls_differ / result.acceptance.items
                if result.acceptance.items
                else None
            ),
        )
    print_table(differ)

    timing = _table(
        f"Time and tokens {against}",
        (),
        (
            "Items",
            "Timed",
            "Median seconds",
            "Longest seconds",
            "Input tokens",
            "Output tokens",
            "Reasoning tokens",
        ),
    )
    for result in scored:
        assert result.acceptance is not None
        timed = list(result.usage.values())
        values = ["not timed"] * 5
        if timed:
            seconds = [used.seconds for used in timed]
            total = combined_usage(timed, 0.0)
            values = [
                f"{median(seconds):.1f}",
                f"{max(seconds):.1f}",
                *(
                    "none" if tokens is None else f"{tokens:,}"
                    for tokens in (
                        total.prompt_tokens,
                        total.completion_tokens,
                        total.reasoning_tokens,
                    )
                ),
            ]
        timing.add_row(
            escape(result.title),
            result.prompt,
            str(result.acceptance.items),
            str(len(timed)),
            *values,
        )
    print_table(timing)
    console.print(
        f"The seconds are per pair. The time of a pair is the time of all the calls "
        f"for it. A judge makes {JUDGE_CALLS} calls, one after another. The judges of "
        "a majority run at the same time, so the slowest one sets the time. The tokens "
        "are the sum over the timed pairs, and a majority has the tokens of its three "
        "judges. A decision model gives no tokens. An answer that was saved without "
        "its usage is not timed."
    )

    missing = [result for result in results if result.not_scored]
    if missing:
        table = _table(f"Methods not scored {against}", ("Reason",), ())
        for result in missing:
            table.add_row(
                escape(result.title), result.prompt, escape(result.not_scored or "")
            )
        print_table(table)


def print_failures(answers: Mapping[str, MethodAnswers]) -> None:
    """Print each failed call of a model."""
    for method_id, given in answers.items():
        for failure in given.failures:
            reason = failure if len(failure) <= 240 else failure[:237] + "..."
            console.print(f"{method_id}: {reason}", markup=False)


def print_benchmark(benchmark: Benchmark) -> None:
    """Print the tables of each annotator, the failed calls, and a note on the prompts."""
    console.print(
        f"{len(benchmark.items)} pairs have a label of at least one annotator."
    )
    for annotator, results in benchmark.results.items():
        console.print(f"[bold]Labels of {escape(annotator)}[/bold]")
        console.print(
            f"{escape(annotator)} labelled {len(benchmark.labels[annotator])} pairs."
        )
        print_results(annotator, results)
    print_failures(benchmark.answers)
    console.print(
        f"The {TUNED} prompt is optimistic, because its rules come from all the labels."
    )


__all__ = [
    "ANSWERS_SUFFIX",
    "CACHE",
    "FEW_SHOT",
    "JUDGES",
    "PROMPT_IDS",
    "METHOD",
    "METHODS",
    "PROMPT",
    "PROMPTS",
    "RUBRIC",
    "RUBRIC_GUIDANCE",
    "RUBRIC_QUESTIONS",
    "TUNED",
    "AnswerCache",
    "AnswerSource",
    "Answers",
    "Benchmark",
    "BenchmarkItem",
    "CachedAnswer",
    "Call",
    "DecisionCall",
    "DecisionSource",
    "JudgeCall",
    "JudgeMajority",
    "JudgeSource",
    "Method",
    "MethodAnswers",
    "MethodResult",
    "Prompt",
    "Request",
    "annotator_labels",
    "answers_path",
    "benchmark_items",
    "collect_answers",
    "combined_usage",
    "decision_instructions",
    "decision_probabilities",
    "decision_request",
    "few_shot_examples",
    "question_examples",
    "held_out_decisions",
    "judge_instructions",
    "judge_decisions",
    "print_benchmark",
    "print_failures",
    "print_results",
    "print_table",
    "requests_for",
    "run_benchmark",
    "score_method",
    "score_methods",
    "sent_hash",
    "source_for",
]
