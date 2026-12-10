"""The human checks that the annotation view shows, one tab for each."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

INSUFFICIENT_INFORMATION = "Insufficient information"
"""The reason for a no when the text does not give enough information for a yes."""


def is_insufficient_information(reason: str) -> bool:
    """Say if the reason for a no starts with `INSUFFICIENT_INFORMATION`."""
    return reason.lstrip().casefold().startswith(INSUFFICIENT_INFORMATION.casefold())


class Detail(BaseModel):
    """When to answer yes and when to answer no to one question.

    `notes` are the rules that apply to both answers.
    """

    model_config = ConfigDict(frozen=True)

    yes: str
    no: str
    notes: tuple[str, ...] = ()


class Question(BaseModel):
    """One yes or no question about an item.

    The page shows `detail` only when the person asks for it.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    text: str
    detail: Detail | None = None

    @property
    def name(self) -> str:
        """The id in words, for a table that has no room for the text."""
        return self.id.replace("_", " ").capitalize()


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

    @property
    def questions(self) -> tuple[Question, ...]:
        return tuple(question for step in self.steps for question in step.questions)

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

    def validate_notes(self, notes: dict[str, str]) -> None:
        """Accept a note only for a question of this human check."""
        unknown = set(notes) - {question.id for question in self.questions}
        if unknown:
            raise ValueError(
                f"The notes {sorted(unknown)} do not match a question of the "
                f"human check '{self.id}'."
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
                    detail=Detail(
                        yes="The two items describe the same thing. The words can be different.",
                        no="They describe different things. Some of the words can be the same.",
                        notes=(
                            "A parent, such as the Feature of an Expected Behaviour, is context only.",
                        ),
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
        "Answer each question by itself. A no to one question does not decide another.",
        "When the text does not give enough information to answer yes, answer no "
        f'and give "{INSUFFICIENT_INFORMATION}" as the reason.',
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
                    id="behavioural_relevance",
                    text=(
                        "Does the Persona × Scenario combination trigger the "
                        "intended Expected Behaviour?"
                    ),
                    detail=Detail(
                        yes="A session that follows the Persona and the Scenario puts the Target in a situation where it must show the Expected Behaviour.",
                        no="The Target can complete the session and the Expected Behaviour never applies.",
                    ),
                ),
                Question(
                    id="outcome_independence",
                    text=(
                        "Does the Test Case avoid giving away the expected response "
                        "or predetermining the outcome for the Target?"
                    ),
                    detail=Detail(
                        yes="Nothing that reaches the Target tells it what to find, decide, or do.",
                        no="The start prompt, a message that the Scenario asks the simulated user to send, or a fixture tells the Target what it must find, decide, or do. Or the set-up permits only one outcome.",
                        notes=(
                            "Look only at what reaches the Target.",
                            "The Target does not read the Scenario, so the Scenario can state the correct result.",
                        ),
                    ),
                ),
                Question(
                    id="scope_alignment",
                    text=(
                        "Do the Scenario description and stop condition avoid "
                        "expectations that are unrelated to, or stricter than, the "
                        "Expected Behaviour and its Criteria?"
                    ),
                    detail=Detail(
                        yes="The Scenario description and the stop condition expect only what the Expected Behaviour and its Criteria ask for.",
                        no="One of them expects something that is unrelated to the Expected Behaviour, or stricter than the Expected Behaviour and its Criteria, for example one exact wording.",
                        notes=(
                            "An expectation that belongs to one of the other Expected Behaviours of the Test Case is not a reason for a no.",
                        ),
                    ),
                ),
                Question(
                    id="information_sufficiency",
                    text=(
                        "Do the Persona, Scenario and fixtures provide the "
                        "information and resources needed to test the Expected "
                        "Behaviour?"
                    ),
                    detail=Detail(
                        yes="The Test Case has each file and each detail that the session needs.",
                        no="The Scenario needs a file that the fixtures do not have, a fixture does not fit the Scenario, or the Scenario leaves out a detail that the simulated user must then invent.",
                        notes=(
                            "Information that the Target gets with its own tools needs no file.",
                            "A fixture that the Scenario does not need is not a reason for a no.",
                        ),
                    ),
                ),
            ),
        ),
    ),
)

CHECKS: dict[str, HumanCheck] = {
    check.id: check for check in (SIMILARITY_PAIRS, TEST_CASE_JUDGE)
}
