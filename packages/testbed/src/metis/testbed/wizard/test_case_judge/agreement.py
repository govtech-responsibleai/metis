"""Compare the answers of the Test Case judge with the labels of a person."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from pydantic import BaseModel

from metis.testbed.wizard.annotation import is_insufficient_information

if TYPE_CHECKING:
    from metis.testbed.wizard.annotation import AnnotationQueue, Label
    from metis.testbed.wizard.test_case_judge.judge import JudgeAnswer


class Agreement(BaseModel):
    """The items of one yes or no decision, by the answer of the person and of the judge."""

    both_yes: int = 0
    person_yes_judge_no: int = 0
    person_no_judge_yes: int = 0
    both_no: int = 0

    @property
    def items(self) -> int:
        return (
            self.both_yes
            + self.person_yes_judge_no
            + self.person_no_judge_yes
            + self.both_no
        )

    @property
    def agreement(self) -> float | None:
        """The share of items where the judge gives the answer of the person."""
        return (self.both_yes + self.both_no) / self.items if self.items else None

    @property
    def kappa(self) -> float | None:
        """Cohen's kappa. It is `None` when chance alone gives full agreement."""
        if not self.items:
            return None
        person_yes = (self.both_yes + self.person_yes_judge_no) / self.items
        judge_yes = (self.both_yes + self.person_no_judge_yes) / self.items
        chance = person_yes * judge_yes + (1 - person_yes) * (1 - judge_yes)
        if chance == 1:
            return None
        return ((self.both_yes + self.both_no) / self.items - chance) / (1 - chance)

    def add(self, *, person: bool, judge: bool) -> None:
        if person and judge:
            self.both_yes += 1
        elif person:
            self.person_yes_judge_no += 1
        elif judge:
            self.person_no_judge_yes += 1
        else:
            self.both_no += 1


class AnnotatorAgreement(BaseModel):
    """The agreement of the judge with one person."""

    annotator: str
    questions: dict[str, Agreement]
    """The agreement on each question, by question id."""
    acceptance: Agreement
    """The agreement on the decision to accept the pair: all answers are yes."""


JUDGE = "Test Case judge"


class BadPairsCaught(BaseModel):
    """How many bad pairs of one kind get a no on their question from one reader."""

    kind: str
    question: str
    answered_by: str
    """`JUDGE`, or the name of a person."""
    pairs: int
    """The bad pairs that this reader answered."""
    caught: int


class NoAnswers(BaseModel):
    """The no answers of one reader to one question."""

    answered_by: str
    """`JUDGE`, or the name of a person."""
    question: str
    no: int
    insufficient_information: int
    """The no answers whose reason starts with `INSUFFICIENT_INFORMATION`."""


class JudgeComparison(BaseModel):
    annotators: list[AnnotatorAgreement]
    bad_pairs: list[BadPairsCaught]
    no_answers: list[NoAnswers]


class _Reading(NamedTuple):
    """The answers of one reader for one item, and the reason for each answer."""

    answers: dict[str, bool]
    reasons: dict[str, str]


def _no_answers(
    reader: str, readings: list[_Reading], questions: list[str]
) -> list[NoAnswers]:
    result: list[NoAnswers] = []
    for question in questions:
        reasons = [
            reading.reasons.get(question, "")
            for reading in readings
            if not reading.answers[question]
        ]
        result.append(
            NoAnswers(
                answered_by=reader,
                question=question,
                no=len(reasons),
                insufficient_information=sum(map(is_insufficient_information, reasons)),
            )
        )
    return result


def compare(
    queue: AnnotationQueue, labels: list[Label], answers: list[JudgeAnswer]
) -> JudgeComparison:
    """Compare the judge with each person, by item id and question id.

    An item counts for a person when it has a label of that person and an answer of
    the judge. A bad pair counts for the judge when the judge answered it, and for
    a person when that person labelled it. Each of them catches it with a no to the
    question that its metadata names. The no answers of the judge and of each person
    are counted over the items of the queue that each of them answered.
    """
    judged = {answer.item_id: answer for answer in answers}
    questions = [question.id for question in queue.human_check.questions]
    annotators: dict[str, AnnotatorAgreement] = {}
    for label in labels:
        answer = judged.get(label.item_id)
        if answer is None or all(item.id != label.item_id for item in queue.items):
            continue
        result = annotators.setdefault(
            label.annotator,
            AnnotatorAgreement(
                annotator=label.annotator,
                questions={question: Agreement() for question in questions},
                acceptance=Agreement(),
            ),
        )
        for question in questions:
            result.questions[question].add(
                person=label.answers[question], judge=answer.answers[question]
            )
        result.acceptance.add(person=all(label.answers.values()), judge=answer.accepted)
    readers: dict[str, dict[str, _Reading]] = {
        JUDGE: {
            answer.item_id: _Reading(answer.answers, answer.reasons)
            for answer in answers
        }
    }
    for label in labels:
        readers.setdefault(label.annotator, {})[label.item_id] = _Reading(
            label.answers, label.notes
        )
    bad_pairs: dict[tuple[str, str, str], BadPairsCaught] = {}
    for item in queue.items:
        question = item.metadata.get("bad_question")
        if not isinstance(question, str):
            continue
        kind = str(item.metadata.get("bad_pair"))
        for reader, answered in readers.items():
            if item.id not in answered:
                continue
            caught = bad_pairs.setdefault(
                (kind, question, reader),
                BadPairsCaught(
                    kind=kind, question=question, answered_by=reader, pairs=0, caught=0
                ),
            )
            caught.pairs += 1
            caught.caught += not answered[item.id].answers[question]
    return JudgeComparison(
        annotators=list(annotators.values()),
        bad_pairs=[
            bad_pairs[key]
            for key in sorted(
                bad_pairs, key=lambda key: (key[0], key[1], key[2] != JUDGE, key[2])
            )
        ],
        no_answers=[
            count
            for reader, answered in readers.items()
            for count in _no_answers(
                reader,
                [answered[item.id] for item in queue.items if item.id in answered],
                questions,
            )
        ],
    )
