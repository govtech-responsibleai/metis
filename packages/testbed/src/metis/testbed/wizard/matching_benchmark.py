"""Benchmark the matching methods of the Profile match on the human labels.

Each method decides, for each labelled pairing of the scorer, whether the
reference item and the generated item are the same item. The decisions are
scored against the labels of each annotator separately, and the agreement
between each two annotators is counted on the pairings that both labelled. A scored method gives
one score for each pairing, and a cut-off that is fitted on the labels decides
the match. A judged method answers yes or no `JUDGE_CALLS` times, and the
majority of the calls decides.

A fitted method is fitted on the labels of the other runs and decides the
pairings of the held-out run, one time for each run. So no method is scored on
the labels that set its cut-off.

A method can read more than one prompt. Each prompt of the method gets its own
result, and one more result selects a prompt for each held-out run: the prompt
with the fewest errors on the other runs. So the labels of a run never select
the prompt that decides it.

The answers of the models are saved for each method. A later run calls a model
only for an item whose request changed or that has no answer yet.
"""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path  # noqa: TC003  Typer reads the option types at runtime.
from typing import TYPE_CHECKING, Annotated, Any, Literal, Protocol

import httpx
import openai
import typer
from pydantic import BaseModel, ConfigDict, StrictBool, StrictFloat
from rich.markup import escape
from rich.table import Table

from metis.core.console import console
from metis.core.model_settings import (
    ROLES,
    ModelRole,
    ModelSettingsError,
    load_env,
    resolve_role,
)
from metis.testbed.wizard.annotation import (
    QUEUE_SUFFIX,
    SIMILARITY_PAIRS,
    labels_path,
    read_labels,
    read_queue,
)
from metis.testbed.wizard.calculation import TESTBED_ROOT
from metis.testbed.wizard.embeddings import save_cache, text_hash
from metis.testbed.wizard.profile_match import PROFILE_LEVELS
from metis.testbed.wizard.similarity_threshold import (
    ANNOTATIONS,
    QUEUE_NAME,
    MatchingErrors,
    PairingMetadata,
    best_cutoff,
    format_agreement,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pydantic import JsonValue

    from metis.testbed.wizard.annotation import AnnotationQueue, Label

CACHE = TESTBED_ROOT / "results/matching-benchmark"
ANSWERS_SUFFIX = ".answers.json"
JUDGE_CALLS = 3
WORKERS = 8
RETRIES = 2
TIMEOUT = 60.0
RETRY_STATUS = frozenset({408, 429, 500, 502, 503, 504})
OPENAI_URL = "https://api.openai.com/v1"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
TYPESAFE_URL = "https://api.typesafe.ai/v1"

Group = Literal["threshold", "decision", "judge"]
DecisionApi = Literal["openai", "gemini", "typesafe"]


@dataclass(frozen=True)
class EmbeddingSimilarity:
    """The similarity that the scorer saved for the pairing. It needs no call."""


@dataclass(frozen=True)
class DecisionModel:
    """A decision model that gives the probability that the answer is yes."""

    api: DecisionApi
    model: str


@dataclass(frozen=True)
class JudgeModel:
    """An LLM judge on the gateway that answers yes or no."""

    model: str


@dataclass(frozen=True)
class JudgePanel:
    """The majority of the decisions of other judged methods. It needs no call."""

    members: tuple[str, ...]


MethodKind = EmbeddingSimilarity | DecisionModel | JudgeModel | JudgePanel


@dataclass(frozen=True)
class Method:
    """One matching method of the benchmark."""

    id: str
    title: str
    group: Group
    kind: MethodKind
    prompts: tuple[str, ...] = ("person",)
    """The ids of the prompts in `PROMPTS` that the method reads, in registry order."""

    @property
    def fitted(self) -> bool:
        """A fitted method gives a score, and a cut-off on the labels decides."""
        return isinstance(self.kind, EmbeddingSimilarity | DecisionModel)


JUDGES = ("judge.gpt-6-sol", "judge.claude-sonnet-5-5", "judge.gemini-4-neon")

METHODS: tuple[Method, ...] = (
    Method(
        "embedding-threshold",
        "Best threshold, text-embedding-3-large",
        "threshold",
        EmbeddingSimilarity(),
    ),
    Method(
        "decision.gpt-6-luna",
        "Decision model gpt-6-luna",
        "decision",
        DecisionModel("openai", "gpt-6-luna"),
    ),
    Method(
        "decision.gemini-decision-2",
        "Decision model gemini-decision-2",
        "decision",
        DecisionModel("gemini", "gemini-decision-2"),
        prompts=("person", "levels", "core", "levels-core"),
    ),
    Method(
        "decision.jev",
        "Decision model Jev",
        "decision",
        DecisionModel("typesafe", "jev-latest"),
        prompts=("person", "levels", "core", "levels-core"),
    ),
    Method(
        "judge.gpt-6-sol",
        "Judge GPT-6 Sol",
        "judge",
        JudgeModel("bedrock.gpt-6-sol"),
        prompts=("person", "levels", "core", "levels-core", "reason"),
    ),
    Method(
        "judge.claude-sonnet-5-5",
        "Judge Claude Sonnet 5.5",
        "judge",
        JudgeModel("bedrock.claude-sonnet-5-5"),
    ),
    Method(
        "judge.gemini-4-neon",
        "Judge Gemini 4 Neon",
        "judge",
        JudgeModel("gemini-4-neon"),
    ),
    Method(
        "judges.majority",
        "Majority of the three judges",
        "judge",
        JudgePanel(JUDGES),
    ),
)


def match_instructions() -> str:
    """Return the rules that the person reads, for the models.

    They are the question of the human check, the detail of the question, and
    the notes. The purpose of the human check speaks to the person, so the
    models do not read it.
    """
    question = SIMILARITY_PAIRS.steps[0].questions[0]
    return "\n".join([question.text, question.detail, *SIMILARITY_PAIRS.notes])


LEVELS = (
    "The two items come from Specifications of an AI assistant. A Feature is a "
    "function or a user workflow that the assistant must perform. An Expected "
    "Behaviour describes how the assistant must act while it performs a Feature. "
    "A Criterion is a specific property that a person can assess, and it shows "
    "whether the assistant showed an Expected Behaviour."
)
CORE = (
    "Compare the main requirement that each item states. Answer yes when the two "
    "items state the same main requirement, also when one item gives more detail "
    "or more examples than the other. Answer no when the main requirements are "
    "different, also when the two items are about the same topic. A test: a "
    "Specification that has one of the two items does not need the other."
)
REASON = (
    "First give `reason`: one or two sentences that compare the main requirement "
    "of the two items. Then give `same_item`."
)


@dataclass(frozen=True)
class Prompt:
    """One prompt of the models. It always has the rules that the person reads."""

    id: str
    title: str
    before: str | None = None
    """The text before the rules of the person."""
    after: str | None = None
    """The text after the rules of the person."""
    reason: bool = False
    """A judge gives a `reason` before `same_item`. Only a judge reads it."""


PERSON = "person"

PROMPTS: tuple[Prompt, ...] = (
    Prompt(PERSON, "The rules of the person"),
    Prompt("levels", "The levels of a Specification, then the rules", before=LEVELS),
    Prompt("core", "The rules, then the main requirement", after=CORE),
    Prompt(
        "levels-core",
        "The levels, the rules, and then the main requirement",
        before=LEVELS,
        after=CORE,
    ),
    Prompt(
        "reason",
        "The rules, then a reason before the answer",
        after=REASON,
        reason=True,
    ),
)
PROMPT = {prompt.id: prompt for prompt in PROMPTS}


def prompt_instructions(prompt: Prompt) -> str:
    """Return the text of a prompt: its text before, the rules, its text after."""
    parts = (prompt.before, match_instructions(), prompt.after)
    return "\n".join(part for part in parts if part)


def judge_prompt(prompt: Prompt = PROMPT[PERSON]) -> str:
    """Return the system message of an LLM judge."""
    return (
        "You read a Reference item and a Generated item.\n"
        f"{prompt_instructions(prompt)}\n"
        "Give `same_item`: true for yes, false for no."
    )


def row_title(method: Method, prompt: str) -> str:
    """Return the title of the result of one prompt of a method."""
    return f"{method.title} [{prompt}]" if len(method.prompts) > 1 else method.title


def render_item(content: Mapping[str, JsonValue]) -> str:
    """Return the item as the person sees it: one block for each part, in order."""
    blocks: list[str] = []
    for part in SIMILARITY_PAIRS.steps[0].parts:
        value = content[part.key]
        lines = [part.heading]
        if isinstance(value, dict):
            lines += [f"{key}: {text}" for key, text in value.items()]
        else:
            lines.append(str(value))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


@dataclass(frozen=True)
class BenchmarkItem:
    """One labelled pairing, with the text that each model reads."""

    id: str
    run: str
    level: str
    similarity: float
    text: str


def annotator_labels(
    queue: AnnotationQueue, labels: Sequence[Label]
) -> dict[str, dict[str, bool]]:
    """Return the answer of each annotator for each item of the queue that it labelled.

    The answer is True when the annotator said that the pairing is the same
    item. The annotators are in the order of their names.
    """
    question = SIMILARITY_PAIRS.steps[0].questions[0].id
    queued = {item.id for item in queue.items}
    by_annotator: dict[str, dict[str, bool]] = {}
    for label in labels:
        if label.item_id in queued:
            given = by_annotator.setdefault(label.annotator, {})
            given[label.item_id] = label.answers[question]
    return {name: by_annotator[name] for name in sorted(by_annotator)}


def benchmark_items(
    queue: AnnotationQueue, labels: Mapping[str, Mapping[str, bool]]
) -> list[BenchmarkItem]:
    """Return the pairings that at least one annotator labelled, in queue order."""
    labelled = {item_id for given in labels.values() for item_id in given}
    items: list[BenchmarkItem] = []
    for item in queue.items:
        if item.id not in labelled:
            continue
        metadata = PairingMetadata.model_validate(item.metadata)
        items.append(
            BenchmarkItem(
                id=item.id,
                run=metadata.run,
                level=metadata.level,
                similarity=metadata.similarity,
                text=render_item(item.content),
            )
        )
    return items


class AnnotatorAgreement(BaseModel):
    """How two annotators answer the pairings that both labelled."""

    model_config = ConfigDict(frozen=True)

    first: str
    second: str
    labelled: int
    both_yes: int
    both_no: int
    disagreed: int

    @property
    def agreement(self) -> float | None:
        """The share of the pairings that both labelled where they give the same answer."""
        if not self.labelled:
            return None
        return (self.both_yes + self.both_no) / self.labelled


def annotator_agreement(
    labels: Mapping[str, Mapping[str, bool]],
) -> list[AnnotatorAgreement]:
    """Return the agreement of each two annotators, on the items that both labelled."""
    agreements: list[AnnotatorAgreement] = []
    for first, second in combinations(sorted(labels), 2):
        both = [
            (answer, labels[second][item_id])
            for item_id, answer in labels[first].items()
            if item_id in labels[second]
        ]
        agreements.append(
            AnnotatorAgreement(
                first=first,
                second=second,
                labelled=len(both),
                both_yes=sum(one and other for one, other in both),
                both_no=sum(not one and not other for one, other in both),
                disagreed=sum(one != other for one, other in both),
            )
        )
    return agreements


@dataclass(frozen=True)
class MethodAnswers:
    """What one method answered: a score or the calls of a judge, by item id.

    `unavailable` says why the method made no call.
    `failures` has one message for each item whose call failed.
    """

    scores: Mapping[str, float] = field(default_factory=dict)
    calls: Mapping[str, tuple[bool, ...]] = field(default_factory=dict)
    unavailable: str | None = None
    failures: tuple[str, ...] = ()


class MethodResult(BaseModel):
    """The errors of one prompt of a method on the labels, or why it is not scored.

    `prompt` is None for the result that selects a prompt for each held-out run.
    """

    model_config = ConfigDict(frozen=True)

    method: str
    title: str
    group: Group
    prompt: str | None = PERSON
    not_scored: str | None = None
    decisions: dict[str, bool] = {}
    by_level: dict[str, MatchingErrors] = {}
    all_levels: MatchingErrors | None = None
    by_run: dict[str, MatchingErrors] = {}
    cutoffs: dict[str, float] = {}
    """The cut-off of each held-out run, fitted on the other runs."""
    calls_differ: int | None = None
    """The number of items whose calls do not all give the same answer."""
    selected: dict[str, str] = {}
    """The prompt of each held-out run, selected on the other runs."""


def decision_errors(
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, bool],
    decisions: Mapping[str, bool],
) -> MatchingErrors:
    """Count the items that the decisions decide against the label of one annotator."""
    return MatchingErrors(
        labelled=len(items),
        false_matches=sum(decisions[item.id] and not labels[item.id] for item in items),
        missed_matches=sum(
            not decisions[item.id] and labels[item.id] for item in items
        ),
    )


def held_out_decisions(
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, bool],
    scores: Mapping[str, float],
) -> tuple[dict[str, bool], dict[str, float]]:
    """Decide each run with the cut-off that the other runs give.

    Raises ValueError when the other runs cannot give a cut-off.
    """
    decisions: dict[str, bool] = {}
    cutoffs: dict[str, float] = {}
    for run in sorted({item.run for item in items}):
        training = [
            (scores[item.id], labels[item.id]) for item in items if item.run != run
        ]
        try:
            cutoff = best_cutoff(training)
        except ValueError as exc:
            raise ValueError(f"No cut-off without the run {run}: {exc}") from exc
        cutoffs[run] = cutoff
        for item in items:
            if item.run == run:
                decisions[item.id] = scores[item.id] >= cutoff
    return decisions, cutoffs


def majority(answers: Sequence[bool]) -> bool:
    """Return yes when more than half of the answers are yes."""
    return sum(answers) * 2 > len(answers)


def _decide(answers: MethodAnswers, item: BenchmarkItem, cutoff: float | None) -> bool:
    """Decide an item: the score at the cut-off, or the majority of the calls."""
    if cutoff is None:
        return majority(answers.calls[item.id])
    return answers.scores[item.id] >= cutoff


def selected_decisions(
    method: Method,
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, bool],
    answers: Mapping[str, MethodAnswers],
) -> tuple[dict[str, bool], dict[str, str], dict[str, float]]:
    """Decide each run with the prompt that has the fewest errors on the other runs.

    `answers` has the answers of each prompt of the method, by prompt id. For
    each held-out run, each prompt is fitted on the other runs when the method
    is fitted, and its errors are counted on the other runs. The first prompt
    of `method.prompts` wins a tie. So the labels of the held-out run do not
    select its prompt. Return the decisions, the prompt of each run, and the
    cut-off of each run for a fitted method.

    Raises ValueError when the other runs cannot give a cut-off.
    """
    decisions: dict[str, bool] = {}
    selected: dict[str, str] = {}
    cutoffs: dict[str, float] = {}
    for run in sorted({item.run for item in items}):
        training = [item for item in items if item.run != run]
        best: tuple[int, str, float | None] | None = None
        for prompt in method.prompts:
            given = answers[prompt]
            cutoff = None
            if method.fitted:
                scored = [(given.scores[item.id], labels[item.id]) for item in training]
                try:
                    cutoff = best_cutoff(scored)
                except ValueError as exc:
                    raise ValueError(
                        f"No cut-off without the run {run}: {exc}"
                    ) from exc
            errors = sum(
                _decide(given, item, cutoff) != labels[item.id] for item in training
            )
            if best is None or errors < best[0]:
                best = (errors, prompt, cutoff)
        assert best is not None
        _, prompt, cutoff = best
        selected[run] = prompt
        if cutoff is not None:
            cutoffs[run] = cutoff
        for item in items:
            if item.run == run:
                decisions[item.id] = _decide(answers[prompt], item, cutoff)
    return decisions, selected, cutoffs


def _result(
    method: Method,
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, bool],
    decisions: dict[str, bool],
    *,
    title: str,
    prompt: str | None,
    cutoffs: dict[str, float] | None = None,
    calls_differ: int | None = None,
    selected: dict[str, str] | None = None,
) -> MethodResult:
    levels = {
        level: [item for item in items if item.level == level]
        for level in PROFILE_LEVELS
    }
    runs = sorted({item.run for item in items})
    return MethodResult(
        method=method.id,
        title=title,
        group=method.group,
        prompt=prompt,
        decisions=decisions,
        by_level={
            level: decision_errors(members, labels, decisions)
            for level, members in levels.items()
        },
        all_levels=decision_errors(items, labels, decisions),
        by_run={
            run: decision_errors(
                [item for item in items if item.run == run], labels, decisions
            )
            for run in runs
        },
        cutoffs=cutoffs or {},
        calls_differ=calls_differ,
        selected=selected or {},
    )


def _not_scored(
    method: Method, reason: str, *, title: str, prompt: str | None
) -> MethodResult:
    return MethodResult(
        method=method.id,
        title=title,
        group=method.group,
        prompt=prompt,
        not_scored=reason,
    )


def score_method(
    method: Method,
    prompt: str,
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, bool],
    answers: MethodAnswers,
    person: Mapping[str, MethodResult],
) -> MethodResult:
    """Return the errors of one prompt of a method against the labels of one annotator.

    `person` has the result of the `person` prompt of each method before it.
    """
    title = row_title(method, prompt)
    if isinstance(method.kind, JudgePanel):
        members = [person[member] for member in method.kind.members]
        missing = [member.title for member in members if member.not_scored]
        if missing:
            reason = f"Not scored: {', '.join(missing)}."
            return _not_scored(method, reason, title=title, prompt=prompt)
        return _result(
            method,
            items,
            labels,
            {
                item.id: majority([member.decisions[item.id] for member in members])
                for item in items
            },
            title=title,
            prompt=prompt,
        )
    if answers.unavailable:
        return _not_scored(method, answers.unavailable, title=title, prompt=prompt)
    given = answers.scores if method.fitted else answers.calls
    answered = sum(item.id in given for item in items)
    if answered < len(items):
        reason = f"{answered} of {len(items)} items answered."
        return _not_scored(method, reason, title=title, prompt=prompt)
    if method.fitted:
        try:
            decisions, cutoffs = held_out_decisions(items, labels, answers.scores)
        except ValueError as exc:
            return _not_scored(method, str(exc), title=title, prompt=prompt)
        return _result(
            method,
            items,
            labels,
            decisions,
            title=title,
            prompt=prompt,
            cutoffs=cutoffs,
        )
    return _result(
        method,
        items,
        labels,
        {item.id: majority(answers.calls[item.id]) for item in items},
        title=title,
        prompt=prompt,
        calls_differ=sum(len(set(answers.calls[item.id])) > 1 for item in items),
    )


def score_selected(
    method: Method,
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, bool],
    answers: Mapping[str, MethodAnswers],
    variants: Sequence[MethodResult],
) -> MethodResult:
    """Return the errors of a method whose prompt is selected for each held-out run.

    `answers` has the answers of each prompt, by prompt id, and `variants` has
    the result of each prompt.
    """
    title = f"{method.title}, prompt selected per run"
    missing = [variant.title for variant in variants if variant.not_scored]
    if missing:
        reason = f"Not scored: {', '.join(missing)}."
        return _not_scored(method, reason, title=title, prompt=None)
    try:
        decisions, selected, cutoffs = selected_decisions(
            method, items, labels, answers
        )
    except ValueError as exc:
        return _not_scored(method, str(exc), title=title, prompt=None)
    return _result(
        method,
        items,
        labels,
        decisions,
        title=title,
        prompt=None,
        cutoffs=cutoffs,
        selected=selected,
    )


AnswerKey = tuple[str, str]
"""The id of a method and the id of one of its prompts."""


def score_methods(
    items: Sequence[BenchmarkItem],
    labels: Mapping[str, bool],
    answers: Mapping[AnswerKey, MethodAnswers],
) -> list[MethodResult]:
    """Return the results of each method of `METHODS`, in its order.

    `labels` has the labels of one annotator. Only the items that the annotator
    labelled are scored. A method has one result for each prompt, in the order of its prompts. A
    method with more than one prompt has one more result, which selects a
    prompt for each held-out run. The majority of the judges reads the result
    of the `person` prompt of each judge.
    """
    items = [item for item in items if item.id in labels]
    results: list[MethodResult] = []
    person: dict[str, MethodResult] = {}
    for method in METHODS:
        given = {
            prompt: answers.get((method.id, prompt), MethodAnswers())
            for prompt in method.prompts
        }
        variants = [
            score_method(method, prompt, items, labels, given[prompt], person)
            for prompt in method.prompts
        ]
        results += variants
        person[method.id] = variants[method.prompts.index(PERSON)]
        if len(method.prompts) > 1:
            results.append(score_selected(method, items, labels, given, variants))
    return results


class Unavailable(Exception):
    """A method cannot call its model, for example because a key is not set."""


class AnswerSource(Protocol):
    """Answers one item of a method with one model call.

    `calls` is the number of calls for each item.
    """

    @property
    def model(self) -> str: ...

    @property
    def instructions(self) -> str: ...

    @property
    def calls(self) -> int: ...

    def answer(self, text: str) -> float | bool: ...


def decision_request(
    api: DecisionApi, model: str, instructions: str, text: str
) -> dict[str, Any]:
    """Return the body of one request to a decision API."""
    if api == "openai":
        return {
            "model": model,
            "input": text,
            "questions": [
                {
                    "type": "predicate",
                    "name": "same_item",
                    "instructions": instructions,
                }
            ],
        }
    question = {"same_item": {"type": "noul", "instructions": instructions}}
    if api == "gemini":
        return {"model": model, "input": text, "questions": question}
    return {"model": model, "state": text, "questions": question}


def decision_probability(api: DecisionApi, reply: Any) -> float:
    """Return the probability of yes in a reply of a decision API.

    Raises ValueError with the reply when it has no probability in [0, 1].
    """
    try:
        value = (
            reply["answers"][0]["probability"]
            if api == "openai"
            else reply["answers"]["same_item"]["noul"]
        )
    except (KeyError, IndexError, TypeError):
        value = None
    if isinstance(value, bool) or not isinstance(value, int | float):
        value = None
    if value is None or not 0.0 <= value <= 1.0:
        raise ValueError(
            f"The reply has no probability of yes: {json.dumps(reply)[:1000]}"
        )
    return float(value)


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
    """One call to a decision API gives the probability that the answer is yes."""

    kind: DecisionModel
    url: str
    headers: dict[str, str] = field(repr=False)
    prompt: Prompt = PROMPT[PERSON]
    calls: int = 1
    instructions: str = field(init=False)
    _client: httpx.Client = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.instructions = prompt_instructions(self.prompt)
        self._client = httpx.Client(
            headers=self.headers,
            timeout=TIMEOUT,
            transport=httpx.HTTPTransport(retries=RETRIES),
        )

    @property
    def model(self) -> str:
        return self.kind.model

    def answer(self, text: str) -> float:
        body = decision_request(self.kind.api, self.model, self.instructions, text)
        return decision_probability(self.kind.api, _post(self._client, self.url, body))


class JudgeReply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    same_item: StrictBool


class ReasonedJudgeReply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str
    same_item: StrictBool


JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"same_item": {"type": "boolean"}},
    "required": ["same_item"],
    "additionalProperties": False,
}
REASONED_JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"reason": {"type": "string"}, "same_item": {"type": "boolean"}},
    "required": ["reason", "same_item"],
    "additionalProperties": False,
}


@dataclass
class JudgeSource:
    """One chat completion on the gateway answers yes or no."""

    model: str
    base_url: str | None
    api_key: str = field(repr=False)
    prompt: Prompt = PROMPT[PERSON]
    calls: int = JUDGE_CALLS
    instructions: str = field(init=False)
    _client: openai.OpenAI = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.instructions = judge_prompt(self.prompt)
        self._client = openai.OpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=TIMEOUT,
            max_retries=RETRIES,
        )

    def answer(self, text: str) -> bool:
        response = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": self.instructions},
                {"role": "user", "content": text},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "same_item",
                    "strict": True,
                    "schema": (
                        REASONED_JUDGE_SCHEMA if self.prompt.reason else JUDGE_SCHEMA
                    ),
                },
            },
        )
        content = response.choices[0].message.content or ""
        reply = ReasonedJudgeReply if self.prompt.reason else JudgeReply
        try:
            return reply.model_validate_json(content).same_item
        except ValueError as exc:
            raise ValueError(f"The reply is not a yes or no: {content[:1000]}") from exc


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name)
    if not value:
        raise Unavailable(f"{name} is not set.")
    return value


def source_for(method: Method, prompt: Prompt, env: Mapping[str, str]) -> AnswerSource:
    """Return the model of a method with one prompt.

    Raises Unavailable when a setting is missing.
    """
    kind = method.kind
    if isinstance(kind, JudgeModel):
        settings = resolve_role(ModelRole.JUDGE, env, kind.model)
        if not settings.configured:
            names = " or ".join(ROLES[ModelRole.JUDGE].key_vars)
            raise Unavailable(f"{names} is not set.")
        assert settings.api_key is not None
        return JudgeSource(kind.model, settings.base_url, settings.api_key, prompt)
    if not isinstance(kind, DecisionModel):
        raise ValueError(f"{method.id} calls no model.")
    if prompt.reason:
        raise ValueError(f"The prompt {prompt.id} is for a judge only.")
    if kind.api == "openai":
        key = _required(env, "OPENAI_API_KEY")
        base = env.get("OPENAI_BASE_URL") or OPENAI_URL
        return DecisionSource(
            kind,
            f"{base.rstrip('/')}/decisions",
            {"Authorization": f"Bearer {key}"},
            prompt,
        )
    if kind.api == "gemini":
        key = _required(env, "GEMINI_API_KEY")
        # The key goes in a header, so that no error message shows it in the URL.
        return DecisionSource(
            kind, f"{GEMINI_URL}/decisions", {"x-goog-api-key": key}, prompt
        )
    key = _required(env, "TYPESAFE_API_KEY")
    base = env.get("TYPESAFE_BASE_URL") or TYPESAFE_URL
    return DecisionSource(
        kind,
        f"{base.rstrip('/')}/systemone",
        {"Authorization": f"Bearer {key}"},
        prompt,
    )


class CachedAnswer(BaseModel):
    """The answers to one item, and the hash of the request that gave them."""

    model_config = ConfigDict(extra="forbid")

    sent_hash: str
    values: list[StrictBool] | list[StrictFloat]


class AnswerCache(BaseModel):
    """The saved answers of one prompt of a method.

    The file is `<method-id>.<prompt-id>.answers.json`.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    method: str
    model: str
    answers: dict[str, CachedAnswer] = {}


def sent_hash(source: AnswerSource, text: str) -> str:
    """Return the hash of exactly what a call sends: the model, the instructions, the item."""
    return text_hash(
        json.dumps(
            {"model": source.model, "instructions": source.instructions, "text": text}
        )
    )


def _usable(
    cached: CachedAnswer, expected: str, source: AnswerSource, *, judged: bool
) -> bool:
    """A cached answer is usable when the same request gave it, with the same calls."""
    return (
        cached.sent_hash == expected
        and len(cached.values) == source.calls
        and all(isinstance(value, bool) == judged for value in cached.values)
    )


def _ask(source: AnswerSource, text: str, *, judged: bool) -> list[float] | list[bool]:
    """Call the model `source.calls` times for one item."""
    answers = [source.answer(text) for _ in range(source.calls)]
    if judged:
        if not all(isinstance(answer, bool) for answer in answers):
            raise ValueError(f"A judge answered {answers}, not yes or no.")
        return [bool(answer) for answer in answers]
    return [float(answer) for answer in answers]


def answers_path(cache_dir: Path, method: Method, prompt: Prompt) -> Path:
    """Return the answer file of one prompt of a method.

    The answers of the `person` prompt were saved as `<method-id>.answers.json`
    before a method read more than one prompt. Such a file gets the name of the
    `person` prompt, so that its answers are used again.
    """
    path = cache_dir / f"{method.id}.{prompt.id}{ANSWERS_SUFFIX}"
    unnamed = cache_dir / f"{method.id}{ANSWERS_SUFFIX}"
    if prompt.id == PERSON and not path.exists() and unnamed.exists():
        unnamed.rename(path)
    return path


def collect_answers(
    method: Method,
    prompt: Prompt,
    items: Sequence[BenchmarkItem],
    cache_dir: Path,
    source: AnswerSource,
    *,
    workers: int = WORKERS,
) -> MethodAnswers:
    """Return the answers of a method, and call its model only for what is missing.

    The calls run in a thread pool. Only this thread writes the cache, after
    each answered item, so an interrupted run keeps its answers.
    """
    path = answers_path(cache_dir, method, prompt)
    cache = (
        AnswerCache.model_validate_json(path.read_text(encoding="utf-8"))
        if path.exists()
        else AnswerCache(method=method.id, model=source.model)
    )
    if cache.model != source.model:
        cache = AnswerCache(method=method.id, model=source.model)
    expected = {item.id: sent_hash(source, item.text) for item in items}
    values: dict[str, list[float] | list[bool]] = {}
    missing: list[BenchmarkItem] = []
    for item in items:
        cached = cache.answers.get(item.id)
        if cached is not None and _usable(
            cached, expected[item.id], source, judged=not method.fitted
        ):
            values[item.id] = cached.values
        else:
            missing.append(item)
    failures: list[str] = []
    if missing:
        cache_dir.mkdir(parents=True, exist_ok=True)
        console.print(
            f"{row_title(method, prompt.id)}: calling the model for "
            f"{len(missing)} items.",
            markup=False,
        )
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(_ask, source, item.text, judged=not method.fitted): item
                for item in missing
            }
            for future in as_completed(futures):
                item = futures[future]
                try:
                    answered = future.result()
                except (httpx.HTTPError, openai.OpenAIError, ValueError) as exc:
                    failures.append(f"{item.id}: {exc}")
                    continue
                values[item.id] = answered
                cache.answers[item.id] = CachedAnswer(
                    sent_hash=expected[item.id], values=answered
                )
                save_cache(path, cache)
    if method.fitted:
        return MethodAnswers(
            scores={key: float(found[0]) for key, found in values.items()},
            failures=tuple(failures),
        )
    return MethodAnswers(
        calls={
            key: tuple(bool(value) for value in found) for key, found in values.items()
        },
        failures=tuple(failures),
    )


@dataclass(frozen=True)
class Benchmark:
    """The items, the labels, the answers, and the results of each annotator."""

    items: list[BenchmarkItem]
    labels: dict[str, dict[str, bool]]
    """The labels of each annotator, from `annotator_labels`."""
    answers: dict[AnswerKey, MethodAnswers]
    results: dict[str, list[MethodResult]]
    """The results of `score_methods` against the labels of each annotator."""


def run_benchmark(
    queue_path: Path,
    cache_dir: Path,
    *,
    env: Mapping[str, str],
    sources: Callable[[Method, Prompt, Mapping[str, str]], AnswerSource] | None = None,
) -> Benchmark:
    """Answer each labelled item with each prompt of each method, and score them.

    The answers do not depend on the annotator, so each item is answered once
    and scored against the labels of each annotator.

    `sources` gives the model of a method. The default is `source_for`.
    """
    sources = sources or source_for
    queue = read_queue(queue_path)
    labels = annotator_labels(queue, read_labels(labels_path(queue_path)))
    items = benchmark_items(queue, labels)
    if not items:
        raise ValueError(f"{queue_path.name} has no labelled pairing.")
    answers: dict[AnswerKey, MethodAnswers] = {}
    for method in METHODS:
        if isinstance(method.kind, JudgePanel):
            continue
        for prompt in (PROMPT[prompt_id] for prompt_id in method.prompts):
            key = (method.id, prompt.id)
            if isinstance(method.kind, EmbeddingSimilarity):
                answers[key] = MethodAnswers(
                    scores={item.id: item.similarity for item in items}
                )
                continue
            try:
                source = sources(method, prompt, env)
            except Unavailable as exc:
                answers[key] = MethodAnswers(unavailable=str(exc))
                continue
            answers[key] = collect_answers(method, prompt, items, cache_dir, source)
    return Benchmark(
        items=items,
        labels=labels,
        answers=answers,
        results={
            annotator: score_methods(items, given, answers)
            for annotator, given in labels.items()
        },
    )


def _errors_row(errors: MatchingErrors) -> list[str]:
    return [
        str(errors.labelled),
        str(errors.false_matches),
        str(errors.missed_matches),
        format_agreement(errors),
    ]


def _errors_table(title: str, key: str) -> Table:
    table = Table(title=title)
    table.add_column("Method", no_wrap=True)
    table.add_column(key, no_wrap=True)
    for heading in ("Labelled", "False matches", "Missed matches", "Agreement"):
        table.add_column(heading, justify="right")
    return table


def print_results(
    annotator: str, labelled: int, results: Sequence[MethodResult]
) -> None:
    """Print the tables of the benchmark against the labels of one annotator.

    `labelled` is the number of items that the annotator labelled.
    """
    against = f"against {escape(annotator)}"
    scored = [result for result in results if result.all_levels is not None]
    by_level = _errors_table(f"Matching errors by level {against}", "Level")
    for result in scored:
        by_level.add_section()
        for level, title in PROFILE_LEVELS.items():
            by_level.add_row(
                escape(result.title), title, *_errors_row(result.by_level[level])
            )
        assert result.all_levels is not None
        by_level.add_row(
            escape(result.title), "All levels", *_errors_row(result.all_levels)
        )
    console.print(by_level)

    by_run = _errors_table(f"Matching errors by run {against}", "Run")
    for result in scored:
        by_run.add_section()
        for run, errors in result.by_run.items():
            by_run.add_row(escape(result.title), run, *_errors_row(errors))
    console.print(by_run)
    console.print(
        "A false match is a pairing that the method decides is a match, and the "
        "person said that the two items differ. A missed match is a pairing that "
        "the method decides is not a match, and the person said that they are the "
        "same item."
    )

    cutoffs = Table(title=f"Cut-offs fitted without the held-out run {against}")
    for heading in ("Method", "Held-out run"):
        cutoffs.add_column(heading, no_wrap=True)
    cutoffs.add_column("Cut-off", justify="right")
    for result in scored:
        if result.cutoffs:
            cutoffs.add_section()
        for run, cutoff in result.cutoffs.items():
            cutoffs.add_row(escape(result.title), run, f"{cutoff:.3f}")
    console.print(cutoffs)

    titles = {method.id: method.title for method in METHODS}
    selected = Table(title=f"Prompt selected without the held-out run {against}")
    for heading in ("Method", "Held-out run", "Prompt"):
        selected.add_column(heading, no_wrap=True)
    for result in scored:
        if result.selected:
            selected.add_section()
        for run, prompt in result.selected.items():
            selected.add_row(escape(titles[result.method]), run, prompt)
    console.print(selected)

    differ = Table(title=f"Judges whose {JUDGE_CALLS} calls differ {against}")
    differ.add_column("Method", no_wrap=True)
    for heading in ("Items", "Calls differ", "Share"):
        differ.add_column(heading, justify="right")
    for result in scored:
        if result.calls_differ is not None:
            differ.add_row(
                escape(result.title),
                str(labelled),
                str(result.calls_differ),
                f"{result.calls_differ / labelled:.3f}",
            )
    console.print(differ)

    missing = [result for result in results if result.not_scored]
    if missing:
        table = Table(title=f"Methods not scored {against}")
        table.add_column("Method", no_wrap=True)
        table.add_column("Reason")
        for result in missing:
            table.add_row(escape(result.title), escape(result.not_scored or ""))
        console.print(table)


def print_failures(answers: Mapping[AnswerKey, MethodAnswers]) -> None:
    """Print each failed call of a model."""
    for (method_id, prompt), given in answers.items():
        for failure in given.failures:
            reason = failure if len(failure) <= 240 else failure[:237] + "..."
            console.print(f"{method_id} [{prompt}]: {reason}", markup=False)


def print_annotator_agreement(labels: Mapping[str, Mapping[str, bool]]) -> None:
    """Print the agreement of each two annotators, or say that it needs two."""
    if len(labels) < 2:
        console.print("The agreement between annotators needs a second annotator.")
        return
    table = Table(title="Agreement between annotators")
    for heading in ("Annotator", "Other annotator"):
        table.add_column(heading, no_wrap=True)
    for heading in ("Both labelled", "Both yes", "Both no", "Disagree", "Agreement"):
        table.add_column(heading, justify="right")
    for agreement in annotator_agreement(labels):
        table.add_row(
            escape(agreement.first),
            escape(agreement.second),
            str(agreement.labelled),
            str(agreement.both_yes),
            str(agreement.both_no),
            str(agreement.disagreed),
            "" if agreement.agreement is None else f"{agreement.agreement:.1%}",
        )
    console.print(table)


def benchmark_command(
    annotations: Annotated[
        Path,
        typer.Option(
            exists=True,
            file_okay=False,
            help="Folder with the queue of pairings and its label file.",
        ),
    ] = ANNOTATIONS,
    cache: Annotated[
        Path,
        typer.Option(file_okay=False, help="Folder of the saved model answers."),
    ] = CACHE,
) -> None:
    """Report the matching errors of each matching method against each annotator."""
    queue_path = annotations / f"{QUEUE_NAME}{QUEUE_SUFFIX}"
    try:
        load_env()
        benchmark = run_benchmark(queue_path, cache, env=os.environ)
    except (OSError, ValueError, ModelSettingsError) as exc:
        console.print(f"[red]Cannot run the matching benchmark:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    console.print(
        f"{len(benchmark.items)} pairings have a label of at least one annotator."
    )
    for annotator, results in benchmark.results.items():
        labelled = len(benchmark.labels[annotator])
        console.print(f"[bold]Labels of {escape(annotator)}[/bold]")
        console.print(f"{escape(annotator)} labelled {labelled} pairings.")
        print_results(annotator, labelled, results)
    print_failures(benchmark.answers)
    print_annotator_agreement(benchmark.labels)
    if any(
        result.not_scored
        for results in benchmark.results.values()
        for result in results
    ):
        raise typer.Exit(code=1)


__all__ = [
    "ANSWERS_SUFFIX",
    "CACHE",
    "CORE",
    "JUDGE_CALLS",
    "JUDGE_SCHEMA",
    "LEVELS",
    "METHODS",
    "PERSON",
    "PROMPT",
    "PROMPTS",
    "REASON",
    "REASONED_JUDGE_SCHEMA",
    "AnswerCache",
    "AnswerKey",
    "AnnotatorAgreement",
    "AnswerSource",
    "Benchmark",
    "BenchmarkItem",
    "CachedAnswer",
    "DecisionModel",
    "DecisionSource",
    "EmbeddingSimilarity",
    "JudgeModel",
    "JudgePanel",
    "JudgeSource",
    "Method",
    "MethodAnswers",
    "MethodResult",
    "Prompt",
    "Unavailable",
    "annotator_agreement",
    "annotator_labels",
    "answers_path",
    "benchmark_command",
    "benchmark_items",
    "collect_answers",
    "decision_errors",
    "decision_probability",
    "decision_request",
    "held_out_decisions",
    "judge_prompt",
    "majority",
    "match_instructions",
    "print_annotator_agreement",
    "print_failures",
    "print_results",
    "prompt_instructions",
    "render_item",
    "row_title",
    "run_benchmark",
    "score_method",
    "score_methods",
    "score_selected",
    "selected_decisions",
    "sent_hash",
    "source_for",
]
