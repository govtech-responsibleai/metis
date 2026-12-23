"""The judge session data on the docs site matches what the renderers print for the example
session, and the example keeps nothing that identifies the Langfuse project it came from."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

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
    rows = json.loads(text)["traces"][0]["observations"]
    assert len(rows) == 12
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
    assert example["dialogueObservation"] == "6c19f68eff755329"
    # Behind FastAPI, the same AGENT is still the dialogue observation.
    assert data["fastapi"]["dialogueObservation"] == "6c19f68eff755329"


def test_each_shown_flag_matches_a_section_heading_in_the_evidence() -> None:
    # The flags come from matching headings. If the evidence printed its headings in another
    # form, every flag would turn false, and the check above would still pass.
    example = json.loads(DATA.read_text(encoding="utf-8"))["example"]
    headings = {section["heading"] for section in example["sections"]}
    for graded in example["graded"].values():
        in_evidence = [
            line
            for line in graded["evidence"].splitlines()
            if line.startswith(("### ", "#### ")) and line != "### Observations"
        ]
        assert set(in_evidence) <= headings
        assert sum(graded["shown"]) == len(in_evidence)


def test_the_trace_and_session_scopes_each_hold_the_whole_turn() -> None:
    # The example has one turn, so the trace scope's one item and the session scope's one
    # item both print every section of it.
    data = json.loads(DATA.read_text(encoding="utf-8"))
    headings = [section["heading"] for section in data["example"]["sections"]]
    scopes = data["scopes"]
    assert set(scopes) == {"trace", "session"}
    for scope in scopes.values():
        printed = scope["scopeItem"].splitlines()
        assert all(heading in printed for heading in headings)
    assert set(scopes["trace"]["evidence"]) == {"single", "cumulative"}
    assert scopes["trace"]["evidence"]["cumulative"] == (
        "[There are no turns before the scope item.]"
    )
    assert scopes["session"]["evidence"] == {
        "full": "[The whole session is shown in <scope_item>.]"
    }
