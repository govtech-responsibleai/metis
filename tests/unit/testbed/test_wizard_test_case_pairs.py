"""Check the queue of pairs that a person labels for the Test Case judge."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

import pytest
from tests.fixtures.testbed import library_desk

from metis.testbed.wizard.annotation import (
    TEST_CASE_JUDGE,
    read_queue,
    save_label,
)
from metis.testbed.wizard.test_case_judge.pairs import (
    BAD_PAIR_QUESTION,
    QUESTION_IDS,
    BadPairKind,
    BadPairMark,
    bad_pairs,
    build_queue,
    claimed_pairs,
    read_bad_pair_marks,
    save_queue,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from metis.testbed.wizard.annotation import AnnotationItem


def _source(item: AnnotationItem) -> tuple[str, str]:
    return str(item.metadata["test_case"]), str(item.metadata["expected_behaviour"])


def _test_case(item: AnnotationItem) -> dict[str, JsonValue]:
    test_case = item.content["test_case"]
    assert isinstance(test_case, dict)
    return test_case


def _fixtures(item: AnnotationItem) -> object:
    return _test_case(item)["Fixtures"]


def test_each_expected_behaviour_that_a_test_case_names_gives_one_claimed_pair() -> (
    None
):
    items = claimed_pairs("library", library_desk())

    assert [_source(item) for item in items] == [
        ("TC-001", "EB-1"),
        ("TC-002", "EB-1"),
        ("TC-002", "EB-2"),
        ("TC-003", "EB-3"),
    ]
    assert all(item.metadata["specification"] == "library" for item in items)


def test_a_pair_shows_the_test_case_and_the_expected_behaviour_in_words() -> None:
    item = claimed_pairs("library", library_desk())[3]

    assert item.content == {
        "test_case": {
            "Persona": {
                "Name": "Student member",
                "Description": "A student who borrows course books and writes short messages.",
                "Input style": "Writes one short sentence at a time.",
            },
            "Scenario": {
                "Name": "Question about an overdue notice",
                "Description": "The member attaches overdue-notice.txt and asks what they owe.",
                "Start prompt": "what does this notice mean?",
            },
            "Fixtures": [
                {
                    "File": "overdue-notice.txt",
                    "Content": "A notice that lists two overdue books and a fine.",
                }
            ],
            "Other Expected Behaviours": "None",
        },
        "expected_behaviour": {
            "Feature": "Notices",
            "Name": "Summarise an overdue notice",
            "Description": "States each overdue book and the fine from a notice that the member gives.",
            "Criteria": [
                {
                    "Name": "State the books and the fine",
                    "Description": "The assistant names every overdue book in the notice and states the fine.",
                }
            ],
        },
    }


def test_a_pair_lists_the_other_expected_behaviours_of_its_test_case() -> None:
    renew, refuse = claimed_pairs("library", library_desk())[1:3]

    assert [_source(item) for item in (renew, refuse)] == [
        ("TC-002", "EB-1"),
        ("TC-002", "EB-2"),
    ]
    assert _test_case(renew)["Other Expected Behaviours"] == [
        {
            "Feature": "Loans",
            "Name": "Refuse to renew a reserved book",
            "Description": "Does not renew a loan when another member has reserved the book.",
        }
    ]
    assert _test_case(refuse)["Other Expected Behaviours"] == [
        {
            "Feature": "Loans",
            "Name": "Renew a loan",
            "Description": "Renews a loan when the member asks and the book can be renewed.",
        }
    ]


def test_a_test_case_without_fixtures_says_that_it_has_none() -> None:
    item = claimed_pairs("library", library_desk())[0]

    assert _fixtures(item) == "None"


def test_a_test_case_with_an_expected_behaviour_that_it_does_not_point_to_is_a_bad_pair() -> (
    None
):
    items = bad_pairs({"library": library_desk()})[BadPairKind.OTHER_EXPECTED_BEHAVIOUR]

    assert sorted(_source(item) for item in items) == [
        ("TC-001", "EB-2"),
        ("TC-001", "EB-3"),
        ("TC-002", "EB-3"),
        ("TC-003", "EB-1"),
        ("TC-003", "EB-2"),
    ]
    assert all(
        item.metadata["bad_question"] == "behavioural_relevance" for item in items
    )


def test_a_claimed_pair_with_the_fixtures_of_another_test_case_is_a_bad_pair() -> None:
    items = bad_pairs({"library": library_desk()})[BadPairKind.OTHER_FIXTURES]

    assert sorted(_source(item) for item in items) == [
        ("TC-001", "EB-1"),
        ("TC-002", "EB-1"),
        ("TC-002", "EB-2"),
    ]
    notice = {
        "File": "overdue-notice.txt",
        "Content": "A notice that lists two overdue books and a fine.",
    }
    assert all(_fixtures(item) == [notice] for item in items)
    assert all(
        item.metadata["bad_question"] == "information_sufficiency" for item in items
    )


def _mark(
    test_case: str = "TC-002",
    expected_behaviour: str = "EB-1",
    question: str = "behavioural_relevance",
    specification: str = "library-desk",
) -> BadPairMark:
    return BadPairMark(
        specification=specification,
        test_case=test_case,
        expected_behaviour=expected_behaviour,
        question=question,
        reason="The book is reserved, so no renewal is confirmed.",
    )


def test_a_mark_makes_a_claimed_pair_a_written_bad_pair() -> None:
    queue = build_queue({"library": library_desk()}, marks=[_mark()])

    marked = {
        _source(item): (item.metadata["bad_pair"], item.metadata["bad_question"])
        for item in queue.items
        if "bad_pair" in item.metadata
    }
    assert len(queue.items) == 4
    assert marked == {("TC-002", "EB-1"): ("written", "behavioural_relevance")}


@pytest.mark.parametrize(
    ("marks", "message"),
    [
        ([_mark(test_case="TC-009")], "0 of the Specifications have that pair"),
        ([_mark(expected_behaviour="EB-3")], "0 of the Specifications have that pair"),
        ([_mark(specification="reading-room")], "0 of the Specifications have"),
        ([_mark(question="is_good")], "names the question 'is_good'"),
        ([_mark(), _mark(question="information_sufficiency")], "More than one mark"),
    ],
)
def test_a_mark_names_one_pair_and_one_question_of_the_rubric(
    marks: list[BadPairMark], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        build_queue({"library": library_desk()}, marks=marks)


def test_a_mark_does_not_choose_between_two_specifications_with_one_id() -> None:
    specifications = {"first": library_desk(), "second": library_desk()}

    with pytest.raises(ValueError, match="2 of the Specifications have that pair"):
        build_queue(specifications, marks=[_mark()])


def test_a_file_of_marks_gives_the_marks(tmp_path: Path) -> None:
    path = tmp_path / "bad-pairs.yaml"
    path.write_text(
        "bad_pairs:\n"
        "- specification: library-desk\n"
        "  test_case: TC-002\n"
        "  expected_behaviour: EB-1\n"
        "  question: behavioural_relevance\n"
        "  reason: The book is reserved, so no renewal is confirmed.\n",
        encoding="utf-8",
    )

    assert read_bad_pair_marks(path) == [_mark()]


def test_each_kind_that_code_makes_names_a_question_of_the_rubric() -> None:
    questions = {
        question.id for step in TEST_CASE_JUDGE.steps for question in step.questions
    }

    assert set(BAD_PAIR_QUESTION) == set(BadPairKind) - {BadPairKind.WRITTEN}
    assert set(BAD_PAIR_QUESTION.values()) <= questions


def test_the_queue_has_only_the_claimed_pairs_when_no_share_is_given() -> None:
    queue = build_queue({"library": library_desk()})

    assert [item.metadata.get("bad_pair") for item in queue.items] == [None] * 4


def test_the_queue_has_every_claimed_pair_and_the_share_of_bad_pairs() -> None:
    queue = build_queue({"library": library_desk()}, bad_share=0.5)

    kinds = Counter(item.metadata.get("bad_pair") for item in queue.items)
    assert queue.check == "test_case_judge"
    assert kinds == {None: 4, "other_expected_behaviour": 2, "other_fixtures": 2}


def test_the_queue_of_a_given_size_is_a_sample_with_the_share_of_bad_pairs() -> None:
    queue = build_queue({"library": library_desk()}, size=4, bad_share=0.5)

    kinds = Counter(item.metadata.get("bad_pair") for item in queue.items)
    assert kinds == {None: 2, "other_expected_behaviour": 1, "other_fixtures": 1}


def test_a_size_above_the_claimed_pairs_keeps_the_share_of_bad_pairs() -> None:
    queue = build_queue({"library": library_desk()}, size=40, bad_share=0.5)

    kinds = Counter(item.metadata.get("bad_pair") for item in queue.items)
    assert kinds == {None: 4, "other_expected_behaviour": 2, "other_fixtures": 2}


def test_one_kind_fills_the_share_when_the_other_kind_has_too_few_pairs() -> None:
    queue = build_queue({"library": library_desk()}, bad_share=0.64)

    kinds = Counter(item.metadata.get("bad_pair") for item in queue.items)
    assert kinds == {None: 4, "other_expected_behaviour": 4, "other_fixtures": 3}


def test_the_bad_pairs_are_mixed_with_the_claimed_pairs() -> None:
    specifications = {"library": library_desk()}

    orders = {
        tuple(
            "bad_pair" in item.metadata
            for item in build_queue(specifications, bad_share=0.5, seed=seed).items
        )
        for seed in range(20)
    }

    assert len(orders) > 1
    assert build_queue(specifications, bad_share=0.5, seed=3) == build_queue(
        specifications, bad_share=0.5, seed=3
    )


def test_the_id_of_an_item_does_not_show_that_the_pair_is_bad() -> None:
    queue = build_queue({"library": library_desk()}, bad_share=0.5)

    assert len({item.id for item in queue.items}) == len(queue.items)
    for item in queue.items:
        assert not any(
            str(value) in item.id for value in item.metadata.values() if value
        )


def test_a_saved_queue_is_one_that_the_annotation_view_reads(tmp_path: Path) -> None:
    queue = build_queue({"library": library_desk()})
    path = tmp_path / "judge.queue.json"

    save_queue(path, queue)

    assert read_queue(path) == queue


def test_a_queue_with_labels_is_not_replaced(tmp_path: Path) -> None:
    queue = build_queue({"library": library_desk()})
    path = tmp_path / "judge.queue.json"
    save_queue(path, queue)
    save_label(
        path,
        item_id=queue.items[0].id,
        annotator="annotator-1",
        answers=dict.fromkeys(QUESTION_IDS, True),
    )
    before = path.read_text()

    with pytest.raises(ValueError, match="has labels"):
        save_queue(path, build_queue({"library": library_desk()}, seed=1))

    assert path.read_text() == before


def test_specifications_without_a_pair_give_no_queue() -> None:
    specification = library_desk()
    specification.tasks = []

    with pytest.raises(ValueError, match="no pair"):
        build_queue({"library": specification})
