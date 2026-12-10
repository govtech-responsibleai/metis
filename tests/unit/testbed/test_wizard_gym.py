"""Offline checks for the Interview Gym. A fixed model reply stands in for the oracle model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.fixtures.wizard.scripted import ScriptedInterviewer
from typer.testing import CliRunner

from metis.testbed.wizard.cli import app
from metis.testbed.wizard.contracts import WizardInput, WizardState
from metis.testbed.wizard.evaluation import (
    MetisWizardTarget,
    MissingCaseInput,
    load_gym_case,
)
from metis.testbed.wizard.gym import (
    Conversation,
    EndedBy,
    InterviewGym,
    OracleDecisionError,
    OracleLog,
    effective_strategy_ratio,
    elicitation_recall,
    save_gym_run,
)

REPOSITORY = Path(__file__).resolve().parents[3]
CASES = REPOSITORY / "tests/fixtures/testbed/cases"
CASE = "library-helpdesk"


def test_gym_case_gives_shortened_initial_input_and_implicit_requirements() -> None:
    initial_input, implicit_requirements = load_gym_case(CASES, CASE)

    assert initial_input.case_id == CASE
    assert initial_input.description.startswith("We run a chat assistant")
    assert [name for name, _ in initial_input.documents] == ["loan-rules.md"]
    assert [requirement.id for requirement in implicit_requirements] == [
        "IR-1",
        "IR-2",
        "IR-3",
    ]
    assert implicit_requirements[1].text.startswith("A member can renew a loan")


def test_gym_case_without_implicit_requirements_is_a_missing_input(
    tmp_path: Path,
) -> None:
    inputs = tmp_path / CASE / "inputs/short"
    inputs.mkdir(parents=True)
    (inputs / "prompt.md").write_text("A product.", encoding="utf-8")

    with pytest.raises(MissingCaseInput, match=r"implicit-requirements\.yaml"):
        load_gym_case(tmp_path, CASE)


def test_metis_target_gives_each_interview_question_and_takes_a_text_reply() -> None:
    target = MetisWizardTarget(ScriptedInterviewer(clarify_questions=2))

    first = target.start(WizardInput(case_id=CASE, description="A library assistant."))
    second = target.respond(first, "It answers questions about loans.")
    review = target.respond(second, "The members of the library use it.")

    assert first.question == "Question 1: what does it do?"
    assert second.question == "Question 2: what does it do?"
    assert review.stage == "behaviours"
    assert review.question is None


class QuestionWizard:
    """A Wizard of another application. Its output is a list of notes."""

    name = "question-wizard"

    def __init__(self, questions: list[str]) -> None:
        self._questions = questions
        self.ended = False

    def _state(self, replies: list[str]) -> WizardState:
        asked = len(replies)
        return WizardState(
            raw=replies,
            output={"notes": list(replies)},
            outcome="awaiting_response",
            stage="interview",
            question=self._questions[asked] if asked < len(self._questions) else None,
        )

    def start(self, evidence: WizardInput) -> WizardState:
        return self._state([])

    def respond(self, state: WizardState, response: object) -> WizardState:
        assert isinstance(response, str)
        return self._state([*state.raw, response])

    def end(self, state: WizardState) -> WizardState:
        self.ended = True
        return WizardState(
            raw=state.raw, output=state.output, outcome="done", stage="done"
        )


class FixedOracleModel:
    """Give the decisions in order, and a numbered reply for each question."""

    name = "fixed-model"

    def __init__(self, *decisions: tuple[list[str], list[str]] | str) -> None:
        self._decisions = list(decisions)
        self.reply_prompts: list[str] = []

    def complete(self, *, system: str, user: str, json_object: bool = False) -> str:
        if json_object:
            decision = self._decisions.pop(0)
            if isinstance(decision, str):
                return decision
            asked_for, asked_directly = decision
            return json.dumps(
                {"asked_for": asked_for, "asked_directly": asked_directly}
            )
        self.reply_prompts.append(f"{system}\n{user}")
        return f"Reply {len(self.reply_prompts)}."


def _gym(model: FixedOracleModel, *, question_budget: int = 10) -> InterviewGym:
    _, implicit_requirements = load_gym_case(CASES, CASE)
    return InterviewGym(
        model=model,
        implicit_requirements=implicit_requirements,
        question_budget=question_budget,
    )


def _initial_input() -> WizardInput:
    return load_gym_case(CASES, CASE)[0]


def test_oracle_user_releases_every_requirement_that_is_asked_for() -> None:
    model = FixedOracleModel((["IR-1", "IR-2"], ["IR-1"]), ([], []))
    wizard = QuestionWizard(["What about privacy and renewals?", "Anything else?"])

    run = _gym(model).interview(wizard, _initial_input())

    assert [turn.model_dump() for turn in run.log.turns] == [
        {
            "turn": 1,
            "asked_for": ["IR-1", "IR-2"],
            "asked_directly": ["IR-1"],
            "released": ["IR-1", "IR-2"],
            "remaining": ["IR-3"],
        },
        {
            "turn": 2,
            "asked_for": [],
            "asked_directly": [],
            "released": [],
            "remaining": ["IR-3"],
        },
    ]
    assert elicitation_recall(run.log) == pytest.approx(2 / 3)
    assert effective_strategy_ratio(run.log) == pytest.approx(1 / 2)
    assert [turn.model_dump() for turn in run.conversation.turns] == [
        {
            "turn": 1,
            "question": "What about privacy and renewals?",
            "reply": "Reply 1.",
        },
        {"turn": 2, "question": "Anything else?", "reply": "Reply 2."},
    ]


def test_reply_step_sees_only_the_released_requirements() -> None:
    model = FixedOracleModel((["IR-2"], ["IR-2"]))
    wizard = QuestionWizard(["How many times can a member renew a loan?"])

    _gym(model).interview(wizard, _initial_input())

    assert "renew a loan two times" in model.reply_prompts[0]
    assert "another member has on loan" not in model.reply_prompts[0]
    assert "English or in Malay" not in model.reply_prompts[0]


def test_interview_stops_at_the_question_budget_and_the_wizard_finishes() -> None:
    model = FixedOracleModel(([], []), ([], []))
    wizard = QuestionWizard(["One?", "Two?", "Three?"])

    run = _gym(model, question_budget=2).interview(wizard, _initial_input())

    assert run.log.ended_by is EndedBy.QUESTION_BUDGET
    assert [turn.question for turn in run.conversation.turns] == ["One?", "Two?"]
    assert wizard.ended
    assert run.candidate.outcome == "done"
    assert run.candidate.output == {"notes": ["Reply 1.", "Reply 2."]}
    assert [event.operation for event in run.candidate.events] == [
        "start",
        "respond",
        "respond",
        "end",
    ]


def test_interview_stops_when_the_wizard_asks_no_more_questions() -> None:
    run = _gym(FixedOracleModel(([], []))).interview(
        QuestionWizard(["One?"]), _initial_input()
    )

    assert run.log.ended_by is EndedBy.WIZARD
    assert len(run.log.turns) == 1


def test_interview_without_a_question_has_no_elicitation() -> None:
    run = _gym(FixedOracleModel()).interview(QuestionWizard([]), _initial_input())

    assert run.log.turns == []
    assert elicitation_recall(run.log) == 0.0
    assert effective_strategy_ratio(run.log) is None


@pytest.mark.parametrize(
    "decision",
    [
        "I think the question asks for IR-1.",
        (["IR-9"], []),
        (["IR-1"], ["IR-2"]),
    ],
    ids=["no JSON object", "unknown id", "direct id that is not asked for"],
)
def test_decision_that_does_not_fit_the_implicit_requirements_stops_the_run(
    decision: tuple[list[str], list[str]] | str,
) -> None:
    gym = _gym(FixedOracleModel(decision))

    with pytest.raises(OracleDecisionError):
        gym.interview(QuestionWizard(["One?"]), _initial_input())


def test_saved_run_gives_the_conversation_and_the_log_back(tmp_path: Path) -> None:
    model = FixedOracleModel((["IR-1"], ["IR-1"]))
    run = _gym(model).interview(QuestionWizard(["Privacy?"]), _initial_input())

    folder = save_gym_run(run, tmp_path / "run")

    conversation = Conversation.model_validate_json(
        (folder / "conversation.json").read_text(encoding="utf-8")
    )
    log = OracleLog.model_validate_json(
        (folder / "oracle-log.json").read_text(encoding="utf-8")
    )
    assert conversation == run.conversation
    assert log == run.log
    assert elicitation_recall(log) == pytest.approx(1 / 3)
    assert json.loads((folder / "candidate.json").read_text(encoding="utf-8"))[
        "output"
    ] == {"notes": ["Reply 1."]}


def test_gym_command_runs_one_case_with_one_oracle_user_and_saves_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "metis.testbed.wizard.cli.GatewayInterviewer",
        lambda: ScriptedInterviewer(clarify_questions=2),
    )
    monkeypatch.setattr(
        "metis.testbed.wizard.cli.GatewayOracleModel",
        lambda: FixedOracleModel((["IR-1"], ["IR-1"]), (["IR-2", "IR-3"], [])),
    )

    result = CliRunner().invoke(
        app,
        [
            "gym",
            CASE,
            "--target-version",
            "feat/test",
            "--cases",
            str(CASES),
            "--results",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0, result.output
    (folder,) = (tmp_path / "gym/metis-wizard/feat-test" / CASE).iterdir()
    conversation = Conversation.model_validate_json(
        (folder / "conversation.json").read_text(encoding="utf-8")
    )
    log = OracleLog.model_validate_json(
        (folder / "oracle-log.json").read_text(encoding="utf-8")
    )
    assert conversation.initial_input == _initial_input()
    assert [turn.question for turn in conversation.turns] == [
        "Question 1: what does it do?",
        "Question 2: what does it do?",
    ]
    assert log.ended_by is EndedBy.WIZARD
    assert [turn.released for turn in log.turns] == [["IR-1"], ["IR-2", "IR-3"]]
    candidate = json.loads((folder / "candidate.json").read_text(encoding="utf-8"))
    assert candidate["outcome"] == "done"
    assert candidate["output"]["tasks"]
