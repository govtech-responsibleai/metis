"""Sample the pairings of the scorer for human labels, and read the labels.

The scorer pairs items one to one and counts every pairing. A person labels a
sample of the pairings in the annotation view. The matching benchmark checks
each matching method on the labels, and the matcher decides which pairings of a
run are matches.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from itertools import zip_longest
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, TypeVar

import typer
import yaml
from pydantic import BaseModel, ConfigDict, Field

from metis.core.console import console
from metis.core.specification import Specification
from metis.testbed.wizard.annotation import (
    QUEUE_SUFFIX,
    SIMILARITY_PAIRS,
    AnnotationItem,
    AnnotationQueue,
    Label,
)
from metis.testbed.wizard.calculation import TESTBED_ROOT, FolderScores
from metis.testbed.wizard.embeddings import text_hash
from metis.testbed.wizard.profile_match import PROFILE_LEVELS

if TYPE_CHECKING:
    from collections.abc import Sequence

ANNOTATIONS = TESTBED_ROOT / "wizard/annotations"
QUEUE_NAME = "similarity-pairs"
QUEUE_SIZE = 50
SIMILARITY_BANDS = 5

_T = TypeVar("_T")


class PairingMetadata(BaseModel):
    """What the queue keeps about a pairing and does not show to the person."""

    model_config = ConfigDict(extra="forbid")

    run: str
    case: str
    level: str
    reference_id: str
    generated_id: str
    similarity: float = Field(ge=0.0, le=1.0)
    embedding_model: str


class Pairing(PairingMetadata):
    """One pairing of the scorer, with the texts that the person compares."""

    reference: dict[str, str]
    generated: dict[str, str]


class LabelledPairing(BaseModel):
    """One pairing with the answer that its annotators agree on."""

    item_id: str
    run: str
    level: str
    similarity: float
    same_item: bool


class MatchingErrors(BaseModel):
    """How the decisions of a matching method differ from the labels."""

    labelled: int
    false_matches: int
    missed_matches: int

    @property
    def error_rate(self) -> float | None:
        if not self.labelled:
            return None
        return (self.false_matches + self.missed_matches) / self.labelled

    @property
    def agreement(self) -> float | None:
        """The share of the labelled pairings where the match is the answer of the person."""
        if not self.labelled:
            return None
        return (
            self.labelled - self.false_matches - self.missed_matches
        ) / self.labelled


def format_agreement(errors: MatchingErrors) -> str:
    """Return the agreement as a percent with one decimal, or nothing without labels."""
    return "" if errors.agreement is None else f"{errors.agreement:.1%}"


def shown_texts(specification: Specification) -> dict[str, dict[str, dict[str, str]]]:
    """Return what the person reads for each item, by level and by item id."""
    shown: dict[str, dict[str, dict[str, str]]] = {
        level: {} for level in PROFILE_LEVELS
    }
    for feature in specification.features:
        shown["features"][feature.id] = {
            "Feature": feature.name,
            "Description": feature.description,
        }
        for behaviour in feature.behaviours:
            shown["behaviours"][behaviour.id] = {
                "Expected Behaviour": behaviour.name,
                "Description": behaviour.description,
                "In the Feature": feature.name,
            }
            for criterion in behaviour.criteria:
                shown["criteria"][criterion.id] = {
                    "Criterion": criterion.name,
                    "Description": criterion.description,
                    "In the Expected Behaviour": behaviour.name,
                }
    return shown


def _scored_specification(path: Path, scored_hash: str | None) -> Specification:
    text = path.read_text(encoding="utf-8")
    if text_hash(text) != scored_hash:
        raise ValueError(f"{path} changed after the run scored it. Run again.")
    return Specification.model_validate(yaml.safe_load(text))


def read_pairings(run: Path) -> list[Pairing]:
    """Return the Profile pairings that a saved run kept, with the texts of their items."""
    pairings: list[Pairing] = []
    for scores_path in sorted(run.glob("cases/*/generated-specification.scores.json")):
        saved = FolderScores.model_validate_json(
            scores_path.read_text(encoding="utf-8")
        )
        if saved.scores is None or saved.reference is None:
            continue
        reference = shown_texts(
            _scored_specification(Path(saved.reference), saved.reference_hash)
        )
        generated = shown_texts(
            _scored_specification(
                scores_path.with_name("generated-specification.yaml"),
                saved.specification_hash,
            )
        )
        for level in PROFILE_LEVELS:
            for match in getattr(saved.scores, level).matches:
                pairings.append(
                    Pairing(
                        run=f"{run.parent.name}.{run.name}",
                        case=scores_path.parent.name,
                        level=level,
                        reference_id=match.reference_id,
                        generated_id=match.generated_id,
                        similarity=match.similarity,
                        embedding_model=saved.embedding_model,
                        reference=reference[level][match.reference_id],
                        generated=generated[level][match.generated_id],
                    )
                )
    if not pairings:
        raise ValueError(f"{run} has no saved pairings.")
    return pairings


def _take_turns(groups: list[list[_T]]) -> list[_T]:
    """Return the first item of each group, then the second of each, and so on."""
    return [item for turn in zip_longest(*groups) for item in turn if item is not None]


def sample_pairings(pairings: list[Pairing], size: int, seed: int) -> list[Pairing]:
    """Return a sample that covers the levels, the similarity range, and the cases.

    The similarity range of the pairings is cut into bands of equal width. Each
    level has one group for each band. The sample takes one pairing from each
    group in turn, and inside a group one pairing from each case in turn.
    """
    rng = random.Random(seed)
    distinct = {
        (pairing.level, json.dumps([pairing.reference, pairing.generated])): pairing
        for pairing in reversed(pairings)
    }
    lowest = min(pairing.similarity for pairing in distinct.values())
    highest = max(pairing.similarity for pairing in distinct.values())
    width = (highest - lowest) / SIMILARITY_BANDS or 1.0
    groups: dict[tuple[str, int], dict[str, list[Pairing]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for key in sorted(distinct):
        pairing = distinct[key]
        band = min(int((pairing.similarity - lowest) / width), SIMILARITY_BANDS - 1)
        groups[pairing.level, band][pairing.case].append(pairing)
    ordered: list[list[Pairing]] = []
    for group in sorted(groups):
        cases = groups[group]
        for case in cases.values():
            rng.shuffle(case)
        ordered.append(_take_turns([cases[case] for case in sorted(cases)]))
    rng.shuffle(ordered)
    sample = _take_turns(ordered)[:size]
    rng.shuffle(sample)
    return sample


def build_queue(runs: list[Path], *, size: int, seed: int) -> AnnotationQueue:
    """Sample the pairings of saved runs into a queue for the annotation view."""
    pairings = [pairing for run in runs for pairing in read_pairings(run)]
    models = sorted({pairing.embedding_model for pairing in pairings})
    if len(models) > 1:
        raise ValueError(
            f"The runs use more than one embedding model: {', '.join(models)}. "
            "A queue takes its pairings from one embedding model."
        )
    return AnnotationQueue(
        check=SIMILARITY_PAIRS.id,
        items=[
            AnnotationItem(
                id=".".join(
                    [
                        pairing.run,
                        pairing.case,
                        pairing.level,
                        pairing.reference_id,
                        pairing.generated_id,
                    ]
                ),
                content={
                    "reference": dict(pairing.reference),
                    "generated": dict(pairing.generated),
                },
                metadata=PairingMetadata.model_validate(
                    pairing.model_dump(exclude={"reference", "generated"})
                ).model_dump(mode="json"),
            )
            for pairing in sample_pairings(pairings, size, seed)
        ],
    )


def labelled_pairings(
    queue: AnnotationQueue, labels: list[Label]
) -> tuple[list[LabelledPairing], int]:
    """Return the pairings whose annotators agree, and how many they disagree on."""
    question = SIMILARITY_PAIRS.steps[0].questions[0].id
    answers: dict[str, set[bool]] = defaultdict(set)
    for label in labels:
        answers[label.item_id].add(label.answers[question])
    labelled: list[LabelledPairing] = []
    disagreed = 0
    for item in queue.items:
        given = answers.get(item.id, set())
        if len(given) > 1:
            disagreed += 1
        if len(given) != 1:
            continue
        metadata = PairingMetadata.model_validate(item.metadata)
        labelled.append(
            LabelledPairing(
                item_id=item.id,
                run=metadata.run,
                level=metadata.level,
                similarity=metadata.similarity,
                same_item=next(iter(given)),
            )
        )
    return labelled, disagreed


def best_cutoff(scored: Sequence[tuple[float, bool]]) -> float:
    """Return the cut-off with the fewest errors on scores with their labels.

    Each entry is a score and whether the person said that it is the same item.
    A score at or above the cut-off decides a match. The candidates are the
    scores and 1.0. When two candidates have the same number of errors, the
    higher one is returned, because a false match makes a generated
    Specification look better than it is.
    """
    if len({same_item for _, same_item in scored}) < 2:
        raise ValueError(
            "The labels need at least one pairing that is the same item and one "
            "that is not."
        )

    def errors(cutoff: float) -> int:
        return sum((score >= cutoff) != same_item for score, same_item in scored)

    candidates = sorted({score for score, _ in scored} | {1.0})
    return min(reversed(candidates), key=errors)


def queue_command(
    runs: Annotated[
        list[Path],
        typer.Argument(
            exists=True,
            file_okay=False,
            help="Folder of a saved run: results/<target>/<version>/<run>.",
        ),
    ],
    annotations: Annotated[
        Path,
        typer.Option(file_okay=False, help="Folder where the queue is written."),
    ] = ANNOTATIONS,
    size: Annotated[
        int, typer.Option(min=1, help="Number of pairings in the queue.")
    ] = QUEUE_SIZE,
    seed: Annotated[int, typer.Option(help="Seed of the sample.")] = 0,
) -> None:
    """Write a sample of the pairings of saved runs as an annotation queue."""
    queue_path = annotations / f"{QUEUE_NAME}{QUEUE_SUFFIX}"
    if queue_path.exists():
        console.print(
            f"[red]Cannot write the queue:[/red] {queue_path} exists. "
            "A label refers to its item, so a queue is not replaced."
        )
        raise typer.Exit(code=2)
    try:
        queue = build_queue(runs, size=size, seed=seed)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Cannot write the queue:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    annotations.mkdir(parents=True, exist_ok=True)
    queue_path.write_text(queue.model_dump_json(indent=2) + "\n", encoding="utf-8")
    console.print(f"Saved {len(queue.items)} pairings: {queue_path}")
    console.print("Label them with: metis-testbed check annotate")


__all__ = [
    "ANNOTATIONS",
    "LabelledPairing",
    "MatchingErrors",
    "Pairing",
    "PairingMetadata",
    "best_cutoff",
    "format_agreement",
    "build_queue",
    "labelled_pairings",
    "queue_command",
    "read_pairings",
    "sample_pairings",
    "shown_texts",
]
