"""Generate and check the data behind the docs page "How the judge reads a session".

The page shows a real two-turn session of the Northstar HR assistant,
``tests/fixtures/northstar_session.json``, as the judge reads it at the ``observation``,
``trace`` and ``session`` scopes. It grades the last turn, so the earlier turn shows up in
the evidence under the ``cumulative`` window. Every text on the page comes from the
renderers that grading uses, so it can't drift from the code. This script writes
``website/docs-site/src/data/judge-session.json``, which holds:

- *example*: the graded turn's observations, the sections that the brief transcript prints
  them as, the earlier turns, and for each graded observation the text inside ``<scope_item>``
  and ``<evidence>`` under the ``cumulative`` window, with a flag for each section of the
  graded turn that the evidence shows.
- *scopes*: for each of the ``trace`` scope's items, one for each turn, and the ``session``
  scope's one item, the text inside ``<scope_item>`` and the text inside ``<evidence>`` under
  each window that the scope allows.
- *fastapi*: the graded turn under an empty web-request span, as a traced web framework such as
  FastAPI records it, with the section titles that each observation prints as.

Run it after any change to the renderers in ``metis.core.trace_processing`` or to
``render_evidence_brief`` in ``metis.library.scope``.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from metis.core.console import console
from metis.core.trace_processing import (
    render_observation_detailed,
    render_observations_brief,
    select_by_observation,
    turns,
)
from metis.core.traces import GradingInput, SessionTraces
from metis.library.scope import SCOPE_DEFINITIONS, render_evidence_brief
from metis.library.taxonomy import EvidenceWindow, Scope

if TYPE_CHECKING:
    from metis.core.traces import Trace

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "northstar_session.json"
DATA = REPO_ROOT / "website" / "docs-site" / "src" / "data" / "judge-session.json"

# A section starts at a heading that names one observation. The "### Observations" heading
# only groups sections, so it does not match.
_HEADING = re.compile(
    r"^#{3,4} (User message|Assistant reply|Hand-off|Return|Observation) \(.*\)$"
)
_ID = re.compile(r'\bid: "([^"]+)"')

_REQUEST_ID = "fastapi-request"


def _ancestors(observation_id: str, trace: Trace) -> list[str]:
    """The ids of the observations that one ran inside, from the root down."""
    by_id = {o.id: o for o in trace.observations}
    chain: list[str] = []
    parent = by_id[observation_id].parent_observation_id
    while parent in by_id:
        chain.insert(0, parent)
        parent = by_id[parent].parent_observation_id
    return chain


def _sections(transcript: str, trace: Trace) -> list[dict[str, Any]]:
    """The sections of a brief transcript, in the order it prints them."""
    sections: list[dict[str, Any]] = []
    for line in transcript.splitlines():
        heading = _HEADING.match(line)
        if heading:
            match = _ID.search(line)
            assert match, f"A section heading has no id: {line}"
            owner = match.group(1)
            sections.append(
                {
                    "owner": owner,
                    "title": heading.group(1),
                    "heading": line,
                    "preview": "",
                    "ancestors": _ancestors(owner, trace),
                }
            )
        elif sections and not sections[-1]["preview"] and line.strip():
            if not line.startswith("#"):
                sections[-1]["preview"] = line.removeprefix("- ")
    return sections


def _brief(trace: Trace) -> str:
    (turn,) = turns((trace,))
    return render_observations_brief(
        [(turn, o) for o in turn.observations], tool_results=True
    )


def _observations(trace: Trace, graded: set[str]) -> list[dict[str, Any]]:
    """The trace's observations, each parent before its children and siblings by start time,
    with Langfuse's own field names and values."""
    children: dict[str | None, list[Any]] = {}
    ids = {o.id for o in trace.observations}
    for observation in trace.observations:
        parent = observation.parent_observation_id
        children.setdefault(parent if parent in ids else None, []).append(observation)
    rows: list[dict[str, Any]] = []

    def visit(parent: str | None) -> None:
        for observation in sorted(
            children.get(parent, []), key=lambda o: o.raw.get("startTime") or ""
        ):
            rows.append(
                {
                    "id": observation.id,
                    "type": observation.type,
                    "name": observation.name,
                    "parentObservationId": observation.parent_observation_id,
                    "startTime": observation.raw.get("startTime"),
                    "endTime": observation.raw.get("endTime"),
                    "graded": observation.id in graded,
                }
            )
            visit(observation.id)

    visit(None)
    return rows


def _turn(traces: tuple[Trace, ...], index: int) -> dict[str, Any]:
    """One turn of the session: its observations, its sections, and for each observation that
    gets a result, the text inside ``<scope_item>`` and ``<evidence>`` under the
    ``cumulative`` window, with a flag for each of the turn's sections that the evidence
    shows."""
    session = GradingInput(traces=traces)
    all_turns = turns(session.traces)
    this = all_turns[index]
    trace = traces[index]
    selected = select_by_observation(all_turns)
    assert isinstance(selected, dict), "The example has no observation to grade."
    sections = _sections(_brief(trace), trace)
    graded: dict[str, Any] = {}
    for item in selected.values():
        turn, observation = item
        if turn.index != this.index:
            continue
        evidence = render_evidence_brief(
            session, Scope.OBSERVATION, item, EvidenceWindow.CUMULATIVE
        )
        # Earlier turns come first, in full. Only this turn's headings are matched, and the
        # page shows each earlier turn as one row.
        lines = set(evidence.split("\n## Turn ")[-1].splitlines())
        graded[observation.id] = {
            "scopeItem": render_observation_detailed(item),
            "evidence": evidence,
            "shown": [section["heading"] in lines for section in sections],
        }
    first = sections[0]
    assert first["title"] == "User message", (
        "A turn should open with the user's message."
    )
    return {
        "number": index + 1,
        "heading": first["heading"],
        "userMessage": first["preview"].removeprefix("User: "),
        "dialogueObservation": this.dialogue_observation.id,
        "observations": _observations(trace, set(graded)),
        "sections": sections,
        "graded": graded,
    }


def _example(traces: tuple[Trace, ...]) -> dict[str, Any]:
    """The graded turn, which is the last, with the earlier turns in the same form."""
    session = GradingInput(traces=traces)
    selected = select_by_observation(turns(session.traces))
    assert isinstance(selected, dict), "The example has no observation to grade."
    item = next(iter(selected.values()))
    last = _turn(traces, len(traces) - 1)
    return {
        **last,
        "turn": last["number"],
        "earlierTurns": [_turn(traces, index) for index in range(len(traces) - 1)],
        # The single window prints the same marker for every observation.
        "singleEvidence": render_evidence_brief(
            session, Scope.OBSERVATION, item, EvidenceWindow.SINGLE
        ),
    }


def _scope(traces: tuple[Trace, ...], scope: Scope) -> dict[str, Any]:
    """Every scope item at ``scope``, printed with the scope's own functions, and its evidence
    under each window that the scope allows. The trace scope has one item for each turn,
    numbered from 1. The session scope has one item, which holds every turn, so its number is
    None."""
    session = GradingInput(traces=traces)
    definition = SCOPE_DEFINITIONS[scope]
    selected = definition.select(session, None)
    items = list(selected.values()) if isinstance(selected, dict) else [selected]
    windows = [w for w in EvidenceWindow if w in definition.windows]
    return {
        "items": [
            {
                "turn": number if scope is Scope.TRACE else None,
                "scopeItem": definition.render(item),
                "evidence": {
                    w.value: render_evidence_brief(session, scope, item, w)
                    for w in windows
                },
            }
            for number, item in enumerate(items, start=1)
        ]
    }


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _stamp(value: datetime) -> str:
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _behind_fastapi(saved: SessionTraces) -> Trace:
    """The graded turn under an empty root span for the web request, as FastAPI records it."""
    trace = saved.traces[-1]
    rows = [dict(row) for row in trace.observations]
    starts = [_time(row["startTime"]) for row in rows if row.get("startTime")]
    ends = [_time(row["endTime"]) for row in rows if row.get("endTime")]
    for row in rows:
        if not row.get("parentObservationId"):
            row["parentObservationId"] = _REQUEST_ID
        row["isRootObservation"] = False
    request = {
        "id": _REQUEST_ID,
        "traceId": trace.id,
        "sessionId": saved.session_id,
        "isRootObservation": True,
        "type": "SPAN",
        "name": "POST /chat",
        "startTime": _stamp(min(starts) - timedelta(milliseconds=1)),
        "endTime": _stamp(max(ends) + timedelta(milliseconds=1)),
    }
    wrapped = saved.model_copy(
        update={
            "traces": (trace.model_copy(update={"observations": (request, *rows)}),)
        }
    )
    (built,) = wrapped.to_traces()
    return built


def _fastapi(saved: SessionTraces) -> dict[str, Any]:
    trace = _behind_fastapi(saved)
    titles: dict[str, list[str]] = {}
    for section in _sections(_brief(trace), trace):
        titles.setdefault(section["owner"], []).append(section["title"])
    rows = _observations(trace, set())
    for row in rows:
        del row["graded"]
        row["sections"] = titles.get(row["id"], [])
    return {
        "dialogueObservation": turns((trace,))[0].dialogue_observation.id,
        "observations": rows,
    }


def build() -> dict[str, Any]:
    """The data that the page reads."""
    saved = SessionTraces.load_file(FIXTURE)
    traces = saved.to_traces()
    return {
        "example": _example(traces),
        "scopes": {s.value: _scope(traces, s) for s in (Scope.TRACE, Scope.SESSION)},
        "fastapi": _fastapi(saved),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check without writing files"
    )
    args = parser.parse_args()
    content = json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
    if args.check:
        if not DATA.is_file() or DATA.read_text(encoding="utf-8") != content:
            console.print(f"Missing or stale: {DATA.relative_to(REPO_ROOT)}")
            console.print("Run make generate-docs.")
            raise SystemExit(1)
        console.print("Judge docs OK")
        return
    DATA.write_text(content, encoding="utf-8")
    console.print(f"Written: {DATA.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
