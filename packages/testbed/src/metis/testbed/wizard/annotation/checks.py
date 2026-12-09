"""The human checks that the annotation view shows, one tab for each."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Question(BaseModel):
    """One yes or no question about an item."""

    model_config = ConfigDict(frozen=True)

    id: str
    text: str


class Part(BaseModel):
    """One part of the content of an item, shown under its heading."""

    model_config = ConfigDict(frozen=True)

    key: str
    heading: str


class Step(BaseModel):
    """The parts that the person sees together, and the questions about them."""

    model_config = ConfigDict(frozen=True)

    parts: tuple[Part, ...]
    questions: tuple[Question, ...]


class HumanCheck(BaseModel):
    """What a person sees and answers for each item of one annotation queue.

    The view shows the steps in order. It shows a step only after the person has
    answered every question of the step before it.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    steps: tuple[Step, ...]

    @property
    def part_keys(self) -> frozenset[str]:
        return frozenset(part.key for step in self.steps for part in step.parts)

    def validate_answers(self, answers: dict[str, bool]) -> None:
        """Accept the answers to every question of the first steps, and no other."""
        expected: set[str] = set()
        for step in self.steps:
            expected |= {question.id for question in step.questions}
            if expected == set(answers):
                return
        raise ValueError(
            f"The answers {sorted(answers)} do not match the questions of "
            f"the human check '{self.id}'."
        )


SIMILARITY_PAIRS = HumanCheck(
    id="similarity_pairs",
    title="Similarity pairs",
    steps=(
        Step(
            parts=(
                Part(key="reference", heading="Reference"),
                Part(key="generated", heading="Generated"),
            ),
            questions=(Question(id="same_item", text="Are they the same item?"),),
        ),
    ),
)

TEST_CASE_JUDGE = HumanCheck(
    id="test_case_judge",
    title="Test Case judge",
    steps=(
        Step(
            parts=(
                Part(key="test_case", heading="Test Case"),
                Part(key="expected_behaviour", heading="Expected Behaviour"),
            ),
            questions=(
                Question(
                    id="tests_expected_behaviour",
                    text="Does the Test Case test the Expected Behaviour?",
                ),
                Question(
                    id="avoids_giving_away_finding",
                    text="Does the Test Case avoid giving away the finding?",
                ),
                Question(
                    id="fixtures_fit",
                    text="Do the fixtures fit the Test Case?",
                ),
            ),
        ),
    ),
)

CHECKS: dict[str, HumanCheck] = {
    check.id: check for check in (SIMILARITY_PAIRS, TEST_CASE_JUDGE)
}
