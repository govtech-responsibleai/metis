"""Select the matcher of the Profile match, and apply it to the pairings of a run.

The matcher is one matching method of the benchmark with one of its prompts. It
decides whether a generated item and a reference item that the scorer pairs are
the same item. The file `annotations/matcher.json` keeps the matcher, so a new
file swaps the method of every later run.

A fitted method has the cut-off with the fewest errors on all the labels of one
annotator. A judge keeps the reasoning effort of the benchmark, and a run calls
the judge with that effort. Its agreement is the held-out agreement of the benchmark, so it is
not measured on the labels that set the cut-off.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path  # noqa: TC003  Typer reads the option types at runtime.
from typing import TYPE_CHECKING, Annotated, Literal

import httpx
import openai
import typer
from pydantic import BaseModel, ConfigDict

from metis.core.console import console
from metis.core.model_settings import ModelSettingsError, load_env
from metis.testbed.wizard.annotation import (
    QUEUE_SUFFIX,
    labels_path,
    read_labels,
    read_queue,
)
from metis.testbed.wizard.contracts import Matcher
from metis.testbed.wizard.embeddings import save_cache
from metis.testbed.wizard.matching_benchmark import (
    CACHE,
    METHODS,
    PERSON,
    PROMPT,
    WORKERS,
    AnswerCache,
    AnswerSource,
    CachedAnswer,
    CallUsage,
    DecisionModel,
    EmbeddingSimilarity,
    JudgeModel,
    JudgePanel,
    Method,
    MethodAnswers,
    Prompt,
    Unavailable,
    annotator_labels,
    benchmark_items,
    collect_answers,
    majority,
    render_item,
    score_methods,
    sent_hash,
    source_for,
)
from metis.testbed.wizard.profile_match import PROFILE_LEVELS, pairing_key
from metis.testbed.wizard.similarity_threshold import (
    ANNOTATIONS,
    QUEUE_NAME,
    PairingMetadata,
    best_cutoff,
    shown_texts,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from metis.core.specification import Specification
    from metis.testbed.wizard.annotation import AnnotationQueue
    from metis.testbed.wizard.contracts import ReasoningEffort, SpecificationScores
    from metis.testbed.wizard.matching_benchmark import AnswerKey

MATCHER_PATH = ANNOTATIONS / "matcher.json"
MATCHER_ANSWERS = "matcher-answers.json"

METHOD = {method.id: method for method in METHODS}


def _method(matcher_method: str, prompt: str) -> Method:
    method = METHOD.get(matcher_method)
    if method is None:
        raise ValueError(f"{matcher_method} is not a method of the matching benchmark.")
    if prompt not in method.prompts:
        raise ValueError(f"The method {method.id} does not read the prompt {prompt}.")
    return method


def _model(method: Method) -> str | None:
    kind = method.kind
    if isinstance(kind, DecisionModel | JudgeModel):
        return kind.model
    if isinstance(kind, JudgePanel):
        models = [METHOD[member].kind for member in kind.members]
        return ", ".join(
            model.model for model in models if isinstance(model, JudgeModel)
        )
    return None


def _effort(method: Method) -> ReasoningEffort | None:
    """Return the reasoning effort of a judge or of the judges of a panel."""
    kind = method.kind
    if isinstance(kind, JudgeModel):
        return kind.effort
    if isinstance(kind, JudgePanel):
        efforts: set[ReasoningEffort | None] = {
            judge.effort
            for judge in (METHOD[member].kind for member in kind.members)
            if isinstance(judge, JudgeModel)
        }
        if len(efforts) > 1:
            raise ValueError(f"The judges of {method.id} differ in effort.")
        return efforts.pop() if efforts else None
    return None


def _calls(method: Method, prompt: str) -> list[tuple[Method, str]]:
    """Return each method and prompt whose model a matcher calls."""
    if isinstance(method.kind, JudgePanel):
        return [(METHOD[member], PERSON) for member in method.kind.members]
    if isinstance(method.kind, EmbeddingSimilarity):
        return []
    return [(method, prompt)]


def select_matcher(
    method_id: str,
    prompt: str,
    queue: AnnotationQueue,
    annotator: str,
    labels: Mapping[str, bool],
    answers: Mapping[AnswerKey, MethodAnswers],
    *,
    queue_name: str,
    now: datetime,
) -> Matcher:
    """Return the matcher of one method and prompt, from the labels of one annotator.

    `answers` has the answers of each method and prompt that the matcher calls.
    The embedding threshold reads the similarity of each pairing in the queue.
    A fitted method gets the cut-off with the fewest errors on all the labels.
    The agreement is the held-out agreement of the benchmark.

    `labels` has the answer of the annotator for each pairing that it labelled.

    Raises ValueError when the annotator labelled no pairing, or when the
    benchmark cannot score the method on the labels.
    """
    method = _method(method_id, prompt)
    items = benchmark_items(queue, {annotator: labels})
    if not items:
        raise ValueError(f"{annotator} labelled no pairing of {queue_name}.")
    given = {
        **answers,
        ("embedding-threshold", PERSON): MethodAnswers(
            scores={item.id: item.similarity for item in items}
        ),
    }
    result = next(
        result
        for result in score_methods(items, labels, given)
        if result.method == method.id and result.prompt == prompt
    )
    if result.not_scored or result.all_levels is None:
        raise ValueError(f"The benchmark cannot score {method.id}: {result.not_scored}")
    agreement = result.all_levels.agreement
    assert agreement is not None
    cutoff = None
    if method.fitted:
        scores = given[method.id, prompt].scores
        cutoff = best_cutoff([(scores[item.id], labels[item.id]) for item in items])
    return Matcher(
        method=method.id,
        prompt=prompt,
        model=_model(method),
        effort=_effort(method),
        cutoff=cutoff,
        embedding_model=PairingMetadata.model_validate(
            queue.items[0].metadata
        ).embedding_model,
        queue=queue_name,
        annotator=annotator,
        labelled_pairings=len(items),
        agreement=agreement,
        selected_at=now,
    )


def write_matcher(path: Path, matcher: Matcher) -> None:
    """Save the matcher, and replace the file in one step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    save_cache(path, matcher)


def read_matcher(path: Path) -> Matcher | None:
    """Return the saved matcher, or None when no matcher is selected."""
    if not path.exists():
        return None
    return Matcher.model_validate_json(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class RunPairing:
    """One pairing of the scorer in a run, with the text that a model reads."""

    key: str
    similarity: float
    text: str


def run_pairings(
    case_id: str,
    scores: SpecificationScores,
    reference: Specification,
    generated: Specification,
) -> list[RunPairing]:
    """Return the Profile pairings of one Test Case, rendered as the queue shows them."""
    shown_reference = shown_texts(reference)
    shown_generated = shown_texts(generated)
    return [
        RunPairing(
            key=pairing_key(case_id, level, match),
            similarity=match.similarity,
            text=render_item(
                {
                    "reference": dict(shown_reference[level][match.reference_id]),
                    "generated": dict(shown_generated[level][match.generated_id]),
                }
            ),
        )
        for level in PROFILE_LEVELS
        for match in getattr(scores, level).matches
    ]


class NoProfileMatch(Exception):
    """The matcher cannot decide the pairings of a run. The message says why."""


class MatcherAnswers(BaseModel):
    """The saved answers of the models of a matcher in one run.

    `caches` has one entry for each method and prompt, as `<method-id>.<prompt-id>`.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    caches: dict[str, AnswerCache] = {}


def _ask(
    source: AnswerSource, text: str
) -> tuple[list[float] | list[bool], list[CallUsage]]:
    replies = [source.answer(text) for _ in range(source.calls)]
    answers = [answer for answer, _ in replies]
    usage = [used for _, used in replies]
    if all(isinstance(answer, bool) for answer in answers):
        return [bool(answer) for answer in answers], usage
    return [float(answer) for answer in answers], usage


def _answers(
    method: Method,
    prompt: Prompt,
    pairings: Sequence[RunPairing],
    path: Path,
    source: AnswerSource,
) -> dict[str, list[float] | list[bool]]:
    """Return the answers of one model, and call it only for what the run has not saved."""
    saved = (
        MatcherAnswers.model_validate_json(path.read_text(encoding="utf-8"))
        if path.exists()
        else MatcherAnswers()
    )
    name = f"{method.id}.{prompt.id}"
    cache = saved.caches.get(name)
    if cache is None or cache.model != source.model:
        cache = AnswerCache(method=method.id, model=source.model)
    saved.caches[name] = cache
    expected = {pairing.key: sent_hash(source, pairing.text) for pairing in pairings}
    values: dict[str, list[float] | list[bool]] = {}
    missing: list[RunPairing] = []
    for pairing in pairings:
        cached = cache.answers.get(pairing.key)
        if (
            cached is not None
            and cached.sent_hash == expected[pairing.key]
            and len(cached.values) == source.calls
        ):
            values[pairing.key] = cached.values
        else:
            missing.append(pairing)
    failures: list[str] = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {
            pool.submit(_ask, source, pairing.text): pairing for pairing in missing
        }
        for future in as_completed(futures):
            pairing = futures[future]
            try:
                answered, used = future.result()
            except (httpx.HTTPError, openai.OpenAIError, ValueError) as exc:
                failures.append(f"{pairing.key}: {exc}")
                continue
            values[pairing.key] = answered
            cache.answers[pairing.key] = CachedAnswer(
                sent_hash=expected[pairing.key], values=answered, usage=used
            )
            save_cache(path, saved)
    if failures:
        raise NoProfileMatch(
            f"The matcher has no answer for {len(failures)} of {len(pairings)} "
            f"pairings. The first failure: {failures[0][:240]}"
        )
    return values


def decide_pairings(
    matcher: Matcher,
    pairings: Sequence[RunPairing],
    *,
    embedding_models: set[str],
    answers_path: Path,
    env: Mapping[str, str],
    sources: Callable[[Method, Prompt, Mapping[str, str]], AnswerSource] | None = None,
) -> dict[str, bool]:
    """Decide whether each pairing of a run is a match, by the key of the pairing.

    The embedding threshold makes no call, and it is valid only for the
    embedding model of its labels. A decision model gives a probability that
    the cut-off decides. A judge decides by the majority of its calls, and the
    majority of the judges by the majority of their decisions. Each judge is
    called with the effort of the matcher.

    Raises NoProfileMatch when the matcher cannot decide every pairing.
    """
    try:
        method = _method(matcher.method, matcher.prompt)
    except ValueError as exc:
        raise NoProfileMatch(str(exc)) from exc
    if method.fitted and matcher.cutoff is None:
        raise NoProfileMatch(f"The matcher {method.id} has no cut-off.")
    if isinstance(method.kind, EmbeddingSimilarity):
        assert matcher.cutoff is not None
        if not embedding_models <= {matcher.embedding_model}:
            raise NoProfileMatch(
                "The matcher is valid for the embedding model "
                f"{matcher.embedding_model}, and the run uses "
                f"{', '.join(sorted(embedding_models))}."
            )
        return {
            pairing.key: pairing.similarity >= matcher.cutoff for pairing in pairings
        }
    sources = sources or source_for
    decided: list[dict[str, bool]] = []
    for called, prompt_id in _calls(method, matcher.prompt):
        prompt = PROMPT[prompt_id]
        if isinstance(called.kind, JudgeModel):
            called = replace(called, kind=replace(called.kind, effort=matcher.effort))
        try:
            source = sources(called, prompt, env)
        except Unavailable as exc:
            raise NoProfileMatch(f"The matcher cannot call its model: {exc}") from exc
        values = _answers(called, prompt, pairings, answers_path, source)
        if called.fitted:
            assert matcher.cutoff is not None
            cutoff = matcher.cutoff
            decided.append({key: found[0] >= cutoff for key, found in values.items()})
        else:
            decided.append(
                {
                    key: majority([bool(value) for value in found])
                    for key, found in values.items()
                }
            )
    if len(decided) == 1:
        return decided[0]
    return {
        pairing.key: majority([decisions[pairing.key] for decisions in decided])
        for pairing in pairings
    }


def select_command(
    method: Annotated[
        str, typer.Option(help="Id of a method of the matching benchmark.")
    ],
    annotator: Annotated[
        str, typer.Option(help="Name of the annotator whose labels select the matcher.")
    ],
    prompt: Annotated[str, typer.Option(help="Id of a prompt of the method.")] = PERSON,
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
    output: Annotated[
        Path, typer.Option(dir_okay=False, help="File of the matcher.")
    ] = MATCHER_PATH,
) -> None:
    """Select the matcher of the Profile match, and save it for later runs."""
    queue_path = annotations / f"{QUEUE_NAME}{QUEUE_SUFFIX}"
    try:
        load_env()
        chosen = _method(method, prompt)
        queue = read_queue(queue_path)
        labels = annotator_labels(queue, read_labels(labels_path(queue_path))).get(
            annotator, {}
        )
        items = benchmark_items(queue, {annotator: labels})
        answers: dict[AnswerKey, MethodAnswers] = {}
        for called, prompt_id in _calls(chosen, prompt):
            source = source_for(called, PROMPT[prompt_id], os.environ)
            answers[called.id, prompt_id] = collect_answers(
                called, PROMPT[prompt_id], items, cache, source
            )
        matcher = select_matcher(
            method,
            prompt,
            queue,
            annotator,
            labels,
            answers,
            queue_name=queue_path.name,
            now=datetime.now(UTC),
        )
    except (OSError, ValueError, Unavailable, ModelSettingsError) as exc:
        console.print(f"[red]Cannot select the matcher:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    write_matcher(output, matcher)
    cutoff = "none" if matcher.cutoff is None else f"{matcher.cutoff:.3f}"
    console.print(
        f"Matcher {matcher.method} with the prompt {matcher.prompt}. Cut-off: {cutoff}. "
        f"Held-out agreement on {matcher.labelled_pairings} labelled pairings: "
        f"{matcher.agreement:.1%}.",
        markup=False,
    )
    console.print(f"Saved: {output}")


__all__ = [
    "MATCHER_ANSWERS",
    "MATCHER_PATH",
    "MatcherAnswers",
    "NoProfileMatch",
    "RunPairing",
    "decide_pairings",
    "read_matcher",
    "run_pairings",
    "select_command",
    "select_matcher",
    "write_matcher",
]
