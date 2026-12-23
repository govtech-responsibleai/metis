"""Check that a person can label an annotation queue and keep every label."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from metis.testbed.wizard.annotation import (
    CHECKS,
    HumanCheck,
    Part,
    Question,
    Step,
    labels_path,
    read_labels,
    read_queue,
    save_label,
)
from metis.testbed.wizard.annotation.view import page, save, tabs

if TYPE_CHECKING:
    from pathlib import Path

PAIRS = {
    "check": "similarity_pairs",
    "items": [
        {
            "id": "pair-1",
            "content": {
                "reference": {"Name": "Refund status"},
                "generated": {"Name": "Refund progress"},
            },
            "metadata": {"similarity": 0.83},
        },
        {
            "id": "pair-2",
            "content": {"reference": "Opening hours", "generated": "Refund policy"},
        },
    ],
}
JUDGE = {
    "check": "test_case_judge",
    "items": [
        {
            "id": "pair-1",
            "content": {
                "test_case": {"Scenario": "A customer asks for a refund."},
                "expected_behaviour": "The assistant states the refund policy.",
            },
        }
    ],
}
JUDGE_ANSWERS = {
    "behavioural_relevance": True,
    "outcome_independence": True,
    "information_sufficiency": False,
}


def _write(folder: Path, name: str, queue: dict[str, Any]) -> Path:
    path = folder / f"{name}.queue.json"
    path.write_text(json.dumps(queue), encoding="utf-8")
    return path


def _post(
    tab: str,
    item_id: str,
    annotator: str,
    answers: dict[str, bool],
    notes: dict[str, str] | None = None,
    other_issues: str = "",
) -> bytes:
    return json.dumps(
        {
            "tab": tab,
            "item_id": item_id,
            "annotator": annotator,
            "answers": answers,
            "notes": notes or {},
            "other_issues": other_issues,
        }
    ).encode()


def test_each_queue_in_the_folder_is_one_tab_with_its_check(tmp_path: Path) -> None:
    _write(tmp_path, "pairs", PAIRS)
    _write(tmp_path, "judge", JUDGE)

    judge, pairs = tabs(tmp_path, "annotator-1")

    assert (judge["id"], pairs["id"]) == ("judge", "pairs")
    assert judge["check"]["title"] == "Test Case judge"
    assert [q["text"] for q in judge["check"]["steps"][0]["questions"]] == [
        "Does the Persona × Scenario combination trigger the intended Expected "
        "Behaviour?",
        "Does the Test Case avoid giving away the expected response or "
        "predetermining the outcome for the Target?",
        "Do the Persona, Scenario and fixtures provide the information and "
        "resources needed to test the Expected Behaviour?",
    ]
    assert [q["text"] for q in pairs["check"]["steps"][0]["questions"]] == [
        "Are they the same item?"
    ]


def test_each_tab_carries_the_purpose_and_the_notes_of_its_check(
    tmp_path: Path,
) -> None:
    _write(tmp_path, "pairs", PAIRS)

    (tab,) = tabs(tmp_path, "annotator-1")

    check = CHECKS["similarity_pairs"]
    assert tab["check"]["purpose"] == check.purpose
    assert tab["check"]["notes"] == check.notes


@pytest.mark.parametrize("check", CHECKS.values(), ids=list(CHECKS))
def test_every_check_says_what_its_labels_are_for(check: HumanCheck) -> None:
    assert check.purpose.strip()
    assert check.notes
    assert all(note.strip() for note in check.notes)


def test_the_page_gets_the_content_of_an_item_without_its_metadata(
    tmp_path: Path,
) -> None:
    _write(tmp_path, "pairs", PAIRS)

    (tab,) = tabs(tmp_path, "annotator-1")

    assert tab["items"][0] == {"id": "pair-1", "content": PAIRS["items"][0]["content"]}


def test_saved_labels_are_there_when_the_view_starts_again(tmp_path: Path) -> None:
    pairs = _write(tmp_path, "pairs", PAIRS)
    _write(tmp_path, "judge", JUDGE)

    save(tmp_path, _post("pairs", "pair-1", "annotator-1", {"same_item": True}))
    save(tmp_path, _post("judge", "pair-1", "annotator-1", JUDGE_ANSWERS))

    judge_tab, pairs_tab = tabs(tmp_path, "annotator-1")
    assert pairs_tab["answers"] == {"pair-1": {"same_item": True}}
    assert judge_tab["answers"] == {"pair-1": JUDGE_ANSWERS}
    assert labels_path(pairs) == tmp_path / "pairs.labels.jsonl"
    assert [label.item_id for label in read_labels(labels_path(pairs))] == ["pair-1"]


def test_a_label_keeps_the_note_of_each_question_that_has_one(tmp_path: Path) -> None:
    queue = _write(tmp_path, "judge", JUDGE)
    notes = {
        "information_sufficiency": " No fixture has the order. ",
        "outcome_independence": " ",
    }

    save(tmp_path, _post("judge", "pair-1", "annotator-1", JUDGE_ANSWERS, notes))

    (label,) = read_labels(labels_path(queue))
    assert label.notes == {"information_sufficiency": "No fixture has the order."}
    (tab,) = tabs(tmp_path, "annotator-1")
    assert tab["notes"] == {"pair-1": label.notes}


def test_a_label_keeps_the_other_issues_of_the_item(tmp_path: Path) -> None:
    queue = _write(tmp_path, "judge", JUDGE)
    _write(tmp_path, "pairs", PAIRS)
    issues = " The Persona contradicts the Scenario. "

    save(tmp_path, _post("judge", "pair-1", "annotator-1", JUDGE_ANSWERS, {}, issues))
    save(tmp_path, _post("pairs", "pair-1", "annotator-1", {"same_item": True}))

    (label,) = read_labels(labels_path(queue))
    assert label.other_issues == "The Persona contradicts the Scenario."
    judge_tab, pairs_tab = tabs(tmp_path, "annotator-1")
    assert judge_tab["other_issues"] == {"pair-1": label.other_issues}
    assert pairs_tab["other_issues"] == {}


def test_a_later_label_replaces_the_earlier_label_of_the_same_annotator(
    tmp_path: Path,
) -> None:
    queue = _write(tmp_path, "pairs", PAIRS)

    save_label(
        queue, item_id="pair-1", annotator="annotator-1", answers={"same_item": True}
    )
    save_label(
        queue, item_id="pair-1", annotator="annotator-1", answers={"same_item": False}
    )

    (label,) = read_labels(labels_path(queue))
    assert label.answers == {"same_item": False}
    assert len(labels_path(queue).read_text().splitlines()) == 2


def test_each_label_records_who_gave_it(tmp_path: Path) -> None:
    queue = _write(tmp_path, "pairs", PAIRS)

    save_label(
        queue, item_id="pair-1", annotator="annotator-1", answers={"same_item": True}
    )
    save_label(
        queue, item_id="pair-1", annotator=" annotator-2 ", answers={"same_item": False}
    )

    assert {
        label.annotator: label.answers for label in read_labels(labels_path(queue))
    } == {"annotator-1": {"same_item": True}, "annotator-2": {"same_item": False}}
    (tab,) = tabs(tmp_path, "annotator-2")
    assert tab["answers"] == {"pair-1": {"same_item": False}}


@pytest.mark.parametrize(
    ("tab", "item_id", "annotator", "answers", "notes"),
    [
        ("other", "pair-1", "annotator-1", {"same_item": True}, {}),
        ("pairs", "pair-9", "annotator-1", {"same_item": True}, {}),
        ("pairs", "pair-1", " ", {"same_item": True}, {}),
        ("pairs", "pair-1", "annotator-1", {}, {}),
        (
            "pairs",
            "pair-1",
            "annotator-1",
            {"same_item": True, "outcome_independence": True},
            {},
        ),
        (
            "pairs",
            "pair-1",
            "annotator-1",
            {"same_item": False},
            {"outcome_independence": "The start prompt states the result."},
        ),
    ],
)
def test_a_label_that_does_not_fit_the_queue_is_refused_and_not_saved(
    tmp_path: Path,
    tab: str,
    item_id: str,
    annotator: str,
    answers: dict[str, bool],
    notes: dict[str, str],
) -> None:
    queue = _write(tmp_path, "pairs", PAIRS)

    with pytest.raises(ValueError):
        save(tmp_path, _post(tab, item_id, annotator, answers, notes))

    assert not labels_path(queue).exists()


@pytest.mark.parametrize(
    "queue",
    [
        {"check": "unknown_check", "items": PAIRS["items"]},
        {"check": "similarity_pairs", "items": []},
        {"check": "similarity_pairs", "items": [PAIRS["items"][0]] * 2},
        {
            "check": "similarity_pairs",
            "items": [{"id": "pair-1", "content": {"reference": "Opening hours"}}],
        },
    ],
)
def test_a_queue_that_the_view_cannot_show_is_refused(
    tmp_path: Path, queue: dict[str, Any]
) -> None:
    with pytest.raises(ValueError):
        read_queue(_write(tmp_path, "pairs", queue))


def test_answers_cover_whole_steps_in_their_order() -> None:
    check = HumanCheck(
        id="two_steps",
        title="Two steps",
        purpose="The labels show that the steps come in their order.",
        notes=("Answer yes when the text is correct.",),
        steps=(
            Step(
                parts=(Part(key="first", heading="First", icon="book-open"),),
                questions=(Question(id="a", text="A?"), Question(id="b", text="B?")),
            ),
            Step(
                parts=(Part(key="second", heading="Second", icon="target"),),
                questions=(Question(id="c", text="C?"),),
            ),
        ),
    )

    check.validate_answers({"a": True, "b": False})
    check.validate_answers({"a": True, "b": False, "c": True})
    for answers in ({"a": True}, {"c": True}, {"a": True, "c": True}):
        with pytest.raises(ValueError):
            check.validate_answers(answers)


def test_the_page_is_one_document_that_loads_no_other_file() -> None:
    html = page()

    assert "<style>" in html
    assert "<script>" in html
    assert 'href="annotation.css"' not in html
    assert 'src="annotation.js"' not in html
