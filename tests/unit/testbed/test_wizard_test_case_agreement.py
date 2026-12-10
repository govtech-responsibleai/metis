"""Check the comparison of the Test Case judge with the labels of a person."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from metis.testbed.wizard.annotation import AnnotationQueue, Label
from metis.testbed.wizard.test_case_judge.agreement import Agreement, compare
from metis.testbed.wizard.test_case_judge.judge import JudgeAnswer

NOW = datetime(2026, 1, 1, tzinfo=UTC)
CONTENT = {"test_case": "A Test Case.", "expected_behaviour": "An Expected Behaviour."}
QUEUE = AnnotationQueue.model_validate(
    {
        "check": "test_case_judge",
        "items": [
            {"id": "claimed-1", "content": CONTENT},
            {"id": "claimed-2", "content": CONTENT},
            {
                "id": "behaviour-1",
                "content": CONTENT,
                "metadata": {
                    "bad_pair": "other_expected_behaviour",
                    "bad_question": "tests_expected_behaviour",
                },
            },
            {
                "id": "behaviour-2",
                "content": CONTENT,
                "metadata": {
                    "bad_pair": "other_expected_behaviour",
                    "bad_question": "tests_expected_behaviour",
                },
            },
            {
                "id": "fixtures-1",
                "content": CONTENT,
                "metadata": {
                    "bad_pair": "other_fixtures",
                    "bad_question": "fixtures_fit",
                },
            },
        ],
    }
)


def _answers(tests: bool, avoids: bool, fits: bool) -> dict[str, bool]:
    return {
        "tests_expected_behaviour": tests,
        "avoids_giving_away_finding": avoids,
        "fixtures_fit": fits,
    }


def _label(item_id: str, annotator: str, *answers: bool) -> Label:
    return Label(
        item_id=item_id,
        annotator=annotator,
        answers=_answers(*answers),
        labelled_at=NOW,
    )


def _judge(item_id: str, *answers: bool) -> JudgeAnswer:
    return JudgeAnswer(
        item_id=item_id,
        model="fixed-model",
        answers=_answers(*answers),
        reasons={},
        judged_at=NOW,
    )


JUDGE = [
    _judge("claimed-1", True, True, True),
    _judge("claimed-2", True, True, True),
    _judge("behaviour-1", False, True, True),
    _judge("behaviour-2", True, True, True),
    _judge("fixtures-1", True, True, False),
]
PERSON = [
    _label("claimed-1", "annotator-1", True, True, True),
    _label("claimed-2", "annotator-1", True, False, True),
    _label("behaviour-1", "annotator-1", False, True, True),
    _label("behaviour-2", "annotator-1", False, True, True),
    _label("fixtures-1", "annotator-1", True, True, False),
]


def test_the_comparison_counts_the_answers_of_each_question_by_item() -> None:
    (annotator,) = compare(QUEUE, PERSON, JUDGE).annotators

    assert annotator.annotator == "annotator-1"
    assert annotator.questions == {
        "tests_expected_behaviour": Agreement(
            both_yes=3, person_no_judge_yes=1, both_no=1
        ),
        "avoids_giving_away_finding": Agreement(both_yes=4, person_no_judge_yes=1),
        "fixtures_fit": Agreement(both_yes=4, both_no=1),
    }
    assert annotator.questions["tests_expected_behaviour"].agreement == 0.8
    assert annotator.questions["fixtures_fit"].agreement == 1.0


def test_the_comparison_counts_the_decision_to_accept_each_pair() -> None:
    (annotator,) = compare(QUEUE, PERSON, JUDGE).annotators

    assert annotator.acceptance == Agreement(
        both_yes=1, person_no_judge_yes=2, both_no=2
    )


@pytest.mark.parametrize(
    ("agreement", "kappa"),
    [
        (Agreement(both_yes=2, both_no=2), 1.0),
        (
            Agreement(
                both_yes=1, person_yes_judge_no=1, person_no_judge_yes=1, both_no=1
            ),
            0.0,
        ),
        (
            Agreement(both_yes=3, person_no_judge_yes=1, both_no=1),
            (0.8 - 0.56) / (1 - 0.56),
        ),
        (Agreement(both_yes=4), None),
        (Agreement(), None),
    ],
)
def test_kappa_is_the_agreement_above_the_agreement_by_chance(
    agreement: Agreement, kappa: float | None
) -> None:
    assert agreement.kappa == pytest.approx(kappa)


def test_the_judge_and_each_person_catch_a_bad_pair_with_a_no_to_its_question() -> None:
    caught = [
        (item.kind, item.question, item.answered_by, item.pairs, item.caught)
        for item in compare(QUEUE, PERSON, JUDGE).bad_pairs
    ]

    assert caught == [
        (
            "other_expected_behaviour",
            "tests_expected_behaviour",
            "Test Case judge",
            2,
            1,
        ),
        ("other_expected_behaviour", "tests_expected_behaviour", "annotator-1", 2, 2),
        ("other_fixtures", "fixtures_fit", "Test Case judge", 1, 1),
        ("other_fixtures", "fixtures_fit", "annotator-1", 1, 1),
    ]


def test_each_person_is_compared_with_the_judge_separately() -> None:
    labels = [*PERSON, _label("claimed-1", "annotator-2", False, True, True)]

    first, second = compare(QUEUE, labels, JUDGE).annotators

    assert (first.annotator, first.acceptance.items) == ("annotator-1", 5)
    assert second.questions["tests_expected_behaviour"] == Agreement(
        person_no_judge_yes=1
    )


def test_an_item_counts_only_with_a_label_and_an_answer_of_the_judge() -> None:
    comparison = compare(QUEUE, PERSON[:3], JUDGE[1:])

    (annotator,) = comparison.annotators
    assert annotator.acceptance.items == 2
    assert {
        item.answered_by: item.pairs
        for item in comparison.bad_pairs
        if item.kind == "other_expected_behaviour"
    } == {"Test Case judge": 2, "annotator-1": 1}
