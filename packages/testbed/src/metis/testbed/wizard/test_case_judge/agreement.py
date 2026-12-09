"""Compare the answers of the Test Case judge with the labels of a person."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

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


class BadPairsCaught(BaseModel):
    """How many bad pairs of one kind get a no from the judge on their question."""

    kind: str
    question: str
    pairs: int
    caught: int


class JudgeComparison(BaseModel):
    annotators: list[AnnotatorAgreement]
    bad_pairs: list[BadPairsCaught]


def compare(
    queue: AnnotationQueue, labels: list[Label], answers: list[JudgeAnswer]
) -> JudgeComparison:
    """Compare the judge with each person, by item id and question id.

    An item counts for a person when it has a label of that person and an answer of
    the judge. A bad pair counts when it has an answer of the judge, and the judge
    catches it with a no to the question that its metadata names.
    """
    judged = {answer.item_id: answer for answer in answers}
    questions = [
        question.id for step in queue.human_check.steps for question in step.questions
    ]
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
    bad_pairs: dict[tuple[str, str], BadPairsCaught] = {}
    for item in queue.items:
        question = item.metadata.get("bad_question")
        answer = judged.get(item.id)
        if not isinstance(question, str) or answer is None:
            continue
        kind = str(item.metadata.get("bad_pair"))
        caught = bad_pairs.setdefault(
            (kind, question),
            BadPairsCaught(kind=kind, question=question, pairs=0, caught=0),
        )
        caught.pairs += 1
        caught.caught += not answer.answers[question]
    return JudgeComparison(
        annotators=list(annotators.values()), bad_pairs=list(bad_pairs.values())
    )
