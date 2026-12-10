"""Check the commands of the Test Case judge with a fixed reply in place of the model."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest
from tests.fixtures.testbed import LIBRARY_DESK
from typer.testing import CliRunner

from metis.core.console import console
from metis.testbed.wizard.annotation import read_queue, save_label
from metis.testbed.wizard.cli import app
from metis.testbed.wizard.test_case_judge.judge import read_judge_answers

if TYPE_CHECKING:
    from pathlib import Path

QUESTION_IDS = [
    "tests_expected_behaviour",
    "avoids_giving_away_finding",
    "fixtures_fit",
]


class FixedModel:
    """Answer yes, except to the fixtures of a Test Case that got the notice of another."""

    model = "fixed-model"

    def reply(self, system: str, user: str, schema: dict[str, Any]) -> str:
        return json.dumps(
            {
                question: {
                    "reason": "A reason.",
                    "answer": question != "fixtures_fit"
                    or "overdue-notice.txt" not in user
                    or "Question about an overdue notice" in user,
                }
                for question in QUESTION_IDS
            }
        )


@pytest.fixture
def invoke(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(
        "metis.testbed.wizard.test_case_judge.cli.GatewayJudgeModel", FixedModel
    )
    monkeypatch.setattr(console, "width", 200)
    runner = CliRunner()

    def run(*arguments: object) -> str:
        result = runner.invoke(app, ["check", "test-case-judge", *map(str, arguments)])
        assert result.exit_code == 0, result.output
        return result.output

    return run


@pytest.fixture
def queue_path(tmp_path: Path, invoke: Any) -> Path:
    path = tmp_path / "judge.queue.json"
    invoke("queue", LIBRARY_DESK, "--queue", path, "--bad-share", 0.5)
    return path


def test_the_queue_command_reads_the_marks_of_the_given_specifications(
    tmp_path: Path, invoke: Any
) -> None:
    path = tmp_path / "judge.queue.json"
    marks = tmp_path / "bad-pairs.yaml"
    marks.write_text(
        "bad_pairs:\n"
        "- specification: library-desk\n"
        "  test_case: TC-003\n"
        "  expected_behaviour: EB-3\n"
        "  question: fixtures_fit\n"
        "  reason: The notice is for another member.\n",
        encoding="utf-8",
    )

    output = invoke("queue", LIBRARY_DESK, "--bad-pairs", marks, "--queue", path)

    bad = [
        item.metadata for item in read_queue(path).items if "bad_pair" in item.metadata
    ]
    assert [(item["test_case"], item["bad_question"]) for item in bad] == [
        ("TC-003", "fixtures_fit")
    ]
    assert len(read_queue(path).items) == 4
    rows = [
        [cell.strip() for cell in line.split("│")[1:-1]]
        for line in output.splitlines()
        if "│" in line
    ]
    assert rows == [
        ["claimed", "", "3"],
        ["written", "fixtures_fit", "1"],
        ["All", "", "4"],
    ]


def test_the_queue_command_writes_a_queue_for_the_annotation_view(
    tmp_path: Path, invoke: Any
) -> None:
    path = tmp_path / "judge.queue.json"

    output = invoke(
        "queue",
        LIBRARY_DESK,
        "--queue",
        path,
        "--size",
        4,
        "--seed",
        2,
        "--bad-share",
        0.5,
    )

    queue = read_queue(path)
    assert queue.check == "test_case_judge"
    assert len(queue.items) == 4
    assert {str(item.metadata["specification"]) for item in queue.items} == {
        str(LIBRARY_DESK)
    }
    assert str(path) in output


def test_the_run_command_saves_the_answers_next_to_the_queue(
    queue_path: Path, invoke: Any
) -> None:
    output = invoke("run", "--queue", queue_path)

    answers = read_judge_answers(queue_path.with_name("judge.judge.jsonl"))
    assert [answer.item_id for answer in answers] == [
        item.id for item in read_queue(queue_path).items
    ]
    assert {answer.model for answer in answers} == {"fixed-model"}
    assert "The judge accepts 6 of 8 pairs." in output


def test_the_compare_command_reports_the_agreement_with_each_person(
    queue_path: Path, invoke: Any
) -> None:
    invoke("run", "--queue", queue_path)
    for item in read_queue(queue_path).items:
        save_label(
            queue_path,
            item_id=item.id,
            annotator="annotator-1",
            answers={
                question: item.metadata.get("bad_question") != question
                for question in QUESTION_IDS
            },
        )

    output = invoke("compare", "--queue", queue_path)

    rows = [
        [cell.strip() for cell in line.split("│")[1:-1]]
        for line in output.splitlines()
        if "│" in line
    ]
    assert "Test Case judge and annotator-1" in output
    assert rows == [
        [
            "Does the Test Case test the Expected Behaviour?",
            "8",
            "0.750",
            "0.000",
            "6",
            "0",
            "2",
            "0",
        ],
        [
            "Does the Test Case avoid giving away the finding?",
            "8",
            "1.000",
            "not defined",
            "8",
            "0",
            "0",
            "0",
        ],
        [
            "Do the fixtures fit the Test Case?",
            "8",
            "1.000",
            "1.000",
            "6",
            "0",
            "0",
            "2",
        ],
        ["Accept the pair", "8", "0.750", "0.500", "4", "0", "2", "2"],
        [
            "other_expected_behaviour",
            "tests_expected_behaviour",
            "Test Case judge",
            "2",
            "0",
        ],
        [
            "other_expected_behaviour",
            "tests_expected_behaviour",
            "annotator-1",
            "2",
            "2",
        ],
        ["other_fixtures", "fixtures_fit", "Test Case judge", "2", "2"],
        ["other_fixtures", "fixtures_fit", "annotator-1", "2", "2"],
    ]


def test_the_compare_command_needs_the_answers_of_the_judge(
    queue_path: Path,
) -> None:
    result = CliRunner().invoke(
        app, ["check", "test-case-judge", "compare", "--queue", str(queue_path)]
    )

    assert result.exit_code == 2
    assert "Cannot compare the judge with the labels" in result.output
