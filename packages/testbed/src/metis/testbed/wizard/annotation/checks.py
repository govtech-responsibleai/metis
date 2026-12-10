"""The human checks that the annotation view shows, one tab for each."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Question(BaseModel):
    """One yes or no question about an item.

    `detail` says when to answer yes and when to answer no. The page shows it
    only when the person asks for it.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    text: str
    detail: str = ""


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

    `purpose` says why a person labels this queue. `notes` are the few rules
    for every item. Keep both short. What a yes and a no mean for one question
    belongs in the `detail` of that question.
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
        "A Wizard gets credit when it generates an item of the reference. A "
        "similarity threshold decides which pairs count as a match, and your "
        "labels set that threshold."
    ),
    notes=("Decide from the text only.",),
    steps=(
        Step(
            parts=(
                Part(key="reference", heading="Reference", icon="book-open"),
                Part(key="generated", heading="Generated", icon="bot"),
            ),
            questions=(
                Question(
                    id="same_item",
                    text="Are they the same item?",
                    detail=(
                        "Answer yes when the two items describe the same thing. "
                        "The words can be different. Answer no when they describe "
                        "different things. Some of the words can be the same. A "
                        "parent, such as the Feature of an Expected Behaviour, is "
                        "context only."
                    ),
                ),
            ),
        ),
    ),
)

TEST_CASE_JUDGE = HumanCheck(
    id="test_case_judge",
    title="Test Case judge",
    purpose=(
        "An LLM judge will check each Test Case that a Wizard writes. We can "
        "trust the judge only if it agrees with a person, and your labels are "
        "that reference."
    ),
    notes=(
        "Decide from the text only.",
        "Answer each question by itself.",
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
                    detail=(
                        "Answer yes when a session that follows the Scenario puts "
                        "the target in a situation where it must show the Expected "
                        "Behaviour. Answer no when the target can complete the "
                        "session and the Expected Behaviour never applies."
                    ),
                ),
                Question(
                    id="avoids_giving_away_finding",
                    text="Does the Test Case avoid giving away the finding?",
                    detail=(
                        "The finding is what the target must discover or decide by "
                        "itself. Answer no when the simulated user tells the target "
                        "the finding, in the start prompt or in a message that the "
                        "Scenario asks for. The target does not read the Scenario, "
                        "so the Scenario can state the correct result."
                    ),
                ),
                Question(
                    id="fixtures_fit",
                    text="Do the fixtures fit the Test Case?",
                    detail=(
                        "A fixture is a file that the target receives. Answer no "
                        "when the Scenario needs a file that the fixtures do not "
                        "have, or when a fixture is not needed or does not fit the "
                        "Scenario. Information that the target gets with its own "
                        "tools needs no file."
                    ),
                ),
            ),
        ),
    ),
)

CHECKS: dict[str, HumanCheck] = {
    check.id: check for check in (SIMILARITY_PAIRS, TEST_CASE_JUDGE)
}
