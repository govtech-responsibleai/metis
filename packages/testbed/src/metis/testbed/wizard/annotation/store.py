"""Read an annotation queue, and read and save the labels of its label file."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from metis.testbed.wizard.annotation.checks import CHECKS, HumanCheck

if TYPE_CHECKING:
    from pathlib import Path

QUEUE_SUFFIX = ".queue.json"
LABELS_SUFFIX = ".labels.jsonl"


class AnnotationItem(BaseModel):
    """One item of a queue. The view shows `content` and never shows `metadata`."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    content: dict[str, JsonValue]
    metadata: dict[str, JsonValue] = Field(default_factory=dict)


class AnnotationQueue(BaseModel):
    """The items that a person labels for one human check."""

    model_config = ConfigDict(extra="forbid")

    check: str
    items: list[AnnotationItem] = Field(min_length=1)

    @model_validator(mode="after")
    def _items_fit_the_check(self) -> Self:
        if self.check not in CHECKS:
            raise ValueError(
                f"Unknown human check '{self.check}'. Known: {sorted(CHECKS)}."
            )
        seen: set[str] = set()
        for item in self.items:
            if item.id in seen:
                raise ValueError(f"The item id '{item.id}' occurs more than once.")
            seen.add(item.id)
            if set(item.content) != self.human_check.part_keys:
                raise ValueError(
                    f"The content of item '{item.id}' must have the keys "
                    f"{sorted(self.human_check.part_keys)}."
                )
        return self

    @property
    def human_check(self) -> HumanCheck:
        return CHECKS[self.check]


class Label(BaseModel):
    """The answers of one annotator for one item."""

    model_config = ConfigDict(extra="forbid")

    item_id: str
    annotator: str
    answers: dict[str, bool]
    notes: dict[str, str] = Field(default_factory=dict)
    """The reason that the annotator gave for an answer, by question id."""
    other_issues: str = ""
    """Any other issue that the annotator found in the item, outside the questions."""
    labelled_at: datetime


def labels_path(queue_path: Path) -> Path:
    """Return the label file of a queue. It is next to the queue."""
    if not queue_path.name.endswith(QUEUE_SUFFIX):
        raise ValueError(f"The name of a queue ends with '{QUEUE_SUFFIX}'.")
    return queue_path.with_name(
        queue_path.name.removesuffix(QUEUE_SUFFIX) + LABELS_SUFFIX
    )


def read_queue(path: Path) -> AnnotationQueue:
    return AnnotationQueue.model_validate_json(path.read_text(encoding="utf-8"))


def read_labels(path: Path) -> list[Label]:
    """Return the current label of each annotator for each item.

    The label file keeps every saved label. A later line replaces an earlier
    line of the same annotator for the same item.
    """
    if not path.exists():
        return []
    current: dict[tuple[str, str], Label] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        label = Label.model_validate_json(line)
        current[(label.annotator, label.item_id)] = label
    return list(current.values())


def save_label(
    queue_path: Path,
    *,
    item_id: str,
    annotator: str,
    answers: dict[str, bool],
    notes: dict[str, str] | None = None,
    other_issues: str = "",
) -> Label:
    """Add one label to the label file of the queue. A note without text is left out."""
    queue = read_queue(queue_path)
    if all(item.id != item_id for item in queue.items):
        raise ValueError(f"The queue has no item '{item_id}'.")
    annotator = annotator.strip()
    if not annotator:
        raise ValueError("A label needs the name of its annotator.")
    queue.human_check.validate_answers(answers)
    notes = {
        question: note.strip()
        for question, note in (notes or {}).items()
        if note.strip()
    }
    queue.human_check.validate_notes(notes)
    label = Label(
        item_id=item_id,
        annotator=annotator,
        answers=answers,
        notes=notes,
        other_issues=other_issues.strip(),
        labelled_at=datetime.now(UTC),
    )
    with labels_path(queue_path).open("a", encoding="utf-8") as file:
        file.write(label.model_dump_json() + "\n")
    return label
