"""The judge session data on the docs site matches what the renderers print for the example
session, and the example keeps nothing that identifies the Langfuse project it came from."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
GENERATOR = ROOT / "packages" / "library" / "scripts" / "generate_judge_docs.py"
FIXTURE = ROOT / "tests" / "fixtures" / "northstar_session.json"
DATA = ROOT / "website" / "docs-site" / "src" / "data" / "judge-session.json"

# The fields of a Langfuse row that METIS reads. Every other field was dropped from the example.
KEPT = {
    "id",
    "traceId",
    "sessionId",
    "parentObservationId",
    "isRootObservation",
    "type",
    "name",
    "level",
    "statusMessage",
    "startTime",
    "endTime",
    "input",
    "output",
    "model",
    "usageDetails",
}


def test_judge_docs_match_the_renderers() -> None:
    result = subprocess.run(
        [sys.executable, str(GENERATOR), "--check"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_the_example_keeps_only_the_fields_metis_reads() -> None:
    text = FIXTURE.read_text(encoding="utf-8")
    traces = json.loads(text)["traces"]
    rows = [row for trace in traces for row in trace["observations"]]
    # Two turns: 4 observations, then 12.
    assert [len(trace["observations"]) for trace in traces] == [4, 12]
    assert all(set(row) <= KEPT for row in rows)
    # A Langfuse public key starts with "pk-lf-", and the project id started with "cmx".
    assert "pk-lf-" not in text
    assert "cmx" not in text


def test_the_example_has_the_sections_and_results_that_the_page_describes() -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    example = data["example"]
    titles = [section["title"] for section in example["sections"]]
    assert len(titles) == 13
    assert titles.count("Hand-off") == 1
    assert titles.count("Return") == 1
    # Every observation but the EVALUATOR gets one result.
    assert len(example["graded"]) == 11
    # The example grades turn 2. Its dialogue observation is turn 2's agent-turn.
    assert example["dialogueObservation"] == "81165c2ee9fb43c6"
    # Behind FastAPI, the same AGENT is still the dialogue observation.
    assert data["fastapi"]["dialogueObservation"] == "81165c2ee9fb43c6"


def _all_turns(example: dict[str, Any]) -> list[dict[str, Any]]:
    """Every turn of the example, the earlier ones first and the graded turn last."""
    return [*example["earlierTurns"], example]


def test_each_shown_flag_matches_a_section_heading_in_the_evidence() -> None:
    # The flags come from matching headings. If the evidence printed its headings in another
    # form, every flag would turn false, and the check above would still pass.
    example = json.loads(DATA.read_text(encoding="utf-8"))["example"]
    for turn in _all_turns(example):
        headings = {section["heading"] for section in turn["sections"]}
        for graded in turn["graded"].values():
            # Earlier turns come first in the evidence. Only the part for the graded
            # observation's own turn is matched against that turn's sections.
            own_turn = graded["evidence"].split("\n## Turn ")[-1]
            in_evidence = [
                line
                for line in own_turn.splitlines()
                if line.startswith(("### ", "#### ")) and line != "### Observations"
            ]
            assert set(in_evidence) <= headings
            assert sum(graded["shown"]) == len(in_evidence)


def test_an_observation_of_turn_1_can_be_graded_and_its_evidence_holds_no_later_turn() -> (
    None
):
    example = json.loads(DATA.read_text(encoding="utf-8"))["example"]
    (earlier,) = example["earlierTurns"]
    # Turn 1 has 4 observations, none of them an EVALUATOR, so each gets a result.
    assert len(earlier["observations"]) == 4
    assert len(earlier["graded"]) == 4
    assert [s["title"] for s in earlier["sections"]][0] == "User message"
    assert earlier["dialogueObservation"] == "df5f59f4469d60d0"
    for graded in earlier["graded"].values():
        lines = graded["evidence"].splitlines()
        assert "## Turn 1" in lines
        assert "## Turn 2" not in lines


def _earlier_turn_heading(data: dict[str, Any]) -> str:
    """The User message heading of turn 1, which comes before the graded turn."""
    (earlier,) = data["example"]["earlierTurns"]
    return earlier["heading"]


def test_cumulative_evidence_starts_with_the_earlier_turn() -> None:
    # Under cumulative, the judge reads every earlier turn in full before the graded turn.
    data = json.loads(DATA.read_text(encoding="utf-8"))
    example = data["example"]
    (earlier,) = example["earlierTurns"]
    assert earlier["number"] == 1
    assert earlier["userMessage"].startswith("Could you approve my annual leave")
    for graded in example["graded"].values():
        lines = graded["evidence"].splitlines()
        assert lines[0] == "## Turn 1"
        assert earlier["heading"] in lines
        assert "## Turn 2" in lines
    assert _earlier_turn_heading(data) not in example["singleEvidence"].splitlines()


def test_the_trace_scope_has_one_item_for_each_turn_and_the_session_scope_has_one() -> (
    None
):
    data = json.loads(DATA.read_text(encoding="utf-8"))
    headings = [section["heading"] for section in data["example"]["sections"]]
    earlier = _earlier_turn_heading(data)
    scopes = data["scopes"]
    assert set(scopes) == {"trace", "session"}
    turn_1, turn_2 = scopes["trace"]["items"]
    assert [turn_1["turn"], turn_2["turn"]] == [1, 2]
    # Turn 2 alone is its scope item. Under cumulative, turn 1 is its evidence.
    assert all(heading in turn_2["scopeItem"].splitlines() for heading in headings)
    assert earlier not in turn_2["scopeItem"].splitlines()
    assert set(turn_2["evidence"]) == {"single", "cumulative"}
    assert earlier in turn_2["evidence"]["cumulative"].splitlines()
    assert earlier not in turn_2["evidence"]["single"].splitlines()
    # Turn 1 has no turn before it, and its evidence never holds turn 2.
    assert earlier in turn_1["scopeItem"].splitlines()
    assert (
        turn_1["evidence"]["cumulative"]
        == "[There are no turns before the scope item.]"
    )
    # The session scope's one item holds both turns.
    (session,) = scopes["session"]["items"]
    assert session["turn"] is None
    printed = session["scopeItem"].splitlines()
    assert earlier in printed
    assert all(heading in printed for heading in headings)
    assert session["evidence"] == {
        "full": "[The whole session is shown in <scope_item>.]"
    }
