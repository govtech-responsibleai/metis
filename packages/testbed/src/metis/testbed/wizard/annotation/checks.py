"""The human checks that the annotation view shows, one tab for each."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Question(BaseModel):
    """One yes or no question about an item."""

    model_config = ConfigDict(frozen=True)

    id: str
    text: str


class Part(BaseModel):
    """One part of the content of an item, shown under its heading.

    `icon` is the name of a Lucide icon. The page shows no icon for a name that
    it does not have.
    """

    model_config = ConfigDict(frozen=True)

    key: str
    heading: str
    icon: str


class Step(BaseModel):
    """The parts that the person sees together, and the questions about them."""

    model_config = ConfigDict(frozen=True)

    parts: tuple[Part, ...]
    questions: tuple[Question, ...]


class HumanCheck(BaseModel):
    """What a person sees and answers for each item of one annotation queue.

    The view shows the steps in order. It shows a step only after the person has
    answered every question of the step before it.

    `purpose` says what the labels are for. `notes` are the things to note for
    this check, such as what a yes and a no mean.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    purpose: str
    notes: tuple[str, ...]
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
    purpose=(
        "Your labels set the similarity threshold. The threshold decides when a "
        "generated item is a match for a reference item."
    ),
    notes=(
        "Answer yes when the two items describe the same thing. The words can be "
        "different.",
        "Answer no when the two items describe different things. Some of the words "
        "can be the same.",
        "An item can show its parent, for example the Feature of an Expected "
        "Behaviour. The parent is context for the item.",
        "Decide from the text only. The order of the pairs is random.",
    ),
    steps=(
        Step(
            parts=(
                Part(key="reference", heading="Reference", icon="book-open"),
                Part(key="generated", heading="Generated", icon="bot"),
            ),
            questions=(Question(id="same_item", text="Are they the same item?"),),
        ),
    ),
)

TEST_CASE_JUDGE = HumanCheck(
    id="test_case_judge",
    title="Test Case judge",
    purpose=(
        "Your labels are the reference for the Test Case judge, an LLM that answers "
        "the same three questions. The judge is used only after it agrees with your "
        "labels."
    ),
    notes=(
        "A simulated user reads the Persona and the Scenario and then talks to the "
        "target. The target receives only the messages of the simulated user and "
        "the fixtures.",
        "Decide from the text only. Each question is independent of the others.",
        "For the first question, answer yes when a session that follows the "
        "Scenario puts the target in a situation where it must show the Expected "
        "Behaviour. Answer no when the target can complete the session and the "
        "Expected Behaviour never applies.",
        "For the second question, the finding is what the target must discover or "
        "decide by itself. Answer no when the simulated user tells the target the "
        "finding, in the start prompt or in a message that the Scenario asks for. "
        "The target does not read the Scenario, so a Scenario can state the correct "
        "result for the simulated user.",
        "For the third question, a fixture is a file that the target receives. "
        "Answer no when the Scenario needs a file that the fixtures do not have. "
        "Answer no when a fixture is not needed or its content does not fit the "
        "Scenario. A Scenario needs no file for information that the target gets "
        "with its own tools or from its connected sources.",
    ),
    steps=(
        Step(
            parts=(
                Part(key="test_case", heading="Test Case", icon="flask-conical"),
                Part(
                    key="expected_behaviour",
                    heading="Expected Behaviour",
                    icon="target",
                ),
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
