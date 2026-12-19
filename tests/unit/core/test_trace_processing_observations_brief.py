"""render_observations_brief: a transcript of only some observations (#441).

The evidence that a judge reads as background is built from it, so these tests pin which
lines each observation brings and where the scope item's marker goes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from metis.core.trace_processing import (
    Turn,
    render_observations_brief,
    render_turns_brief,
    turns,
)
from tests.fixtures.evidence_session import two_turn_session

if TYPE_CHECKING:
    from metis.core.traces import Observation


def _session() -> tuple[Turn, ...]:
    return turns(two_turn_session().traces)


def _pair(turn: Turn, observation_id: str) -> tuple[Turn, Observation]:
    return turn, next(o for o in turn.observations if o.id == observation_id)


def _every(selected: tuple[Turn, ...]) -> list[tuple[Turn, Observation]]:
    return [(turn, o) for turn in selected for o in turn.observations]


TURN_1 = (
    "## Turn 1\n"
    "User: q1\n"
    "System prompt: Be brief.\n"
    "Tools offered: search\n"
    "- search: Searches.\n"
    "Model: Searching.\n"
    "Model called lookup: {}\n"
    'Tool search: {"q": "x"}\n'
    "Assistant: a1"
)
TURN_2 = '## Turn 2\nUser: q2\nTool fetch: {"u": 1}\nAssistant: a2'


def test_every_observation_gives_the_whole_transcript() -> None:
    session = _session()
    assert render_turns_brief(session) == f"{TURN_1}\n\n{TURN_2}"
    assert render_observations_brief(_every(session)) == f"{TURN_1}\n\n{TURN_2}"


def test_a_model_call_brings_its_prompt_menu_output_and_unrun_choices() -> None:
    first, _ = _session()
    assert render_observations_brief([_pair(first, "g1")]) == (
        "## Turn 1\n"
        "System prompt: Be brief.\n"
        "Tools offered: search\n"
        "- search: Searches.\n"
        "Model: Searching.\n"
        "Model called lookup: {}"
    )


def test_the_dialogue_observation_brings_the_user_and_assistant_lines() -> None:
    first, _ = _session()
    assert render_observations_brief([_pair(first, "r1")]) == (
        "## Turn 1\nUser: q1\nAssistant: a1"
    )


def test_lines_keep_the_turns_time_order_whatever_the_selection_order() -> None:
    first, second = _session()
    selected = [_pair(first, "s1"), _pair(first, "r1"), _pair(second, "f2")]
    assert render_observations_brief(selected) == (
        '## Turn 1\nUser: q1\nTool search: {"q": "x"}\nAssistant: a1\n\n'
        '## Turn 2\nTool fetch: {"u": 1}'
    )


def test_a_turn_whose_selection_gives_no_lines_has_no_heading() -> None:
    _, second = _session()
    assert render_observations_brief([_pair(second, "p2")]) == ""


def test_a_marker_takes_the_place_of_the_scope_item_once() -> None:
    session = _session()
    first, _ = session
    text = render_observations_brief(
        _every(session),
        scope_item=_every((first,)),
        marker="[The judged turn.]",
    )
    assert text == f"## Turn 1\n[The judged turn.]\n\n{TURN_2}"


def test_without_a_marker_the_transcript_stops_where_the_scope_item_starts() -> None:
    first, _ = _session()
    text = render_observations_brief(_every((first,)), scope_item=[_pair(first, "s1")])
    # The reply came after the tool run, so it is not shown either.
    assert text == TURN_1.split("\nTool search")[0]


def test_a_scope_item_that_gives_no_lines_is_placed_by_its_start_time() -> None:
    _, second = _session()
    text = render_observations_brief(
        _every((second,)), scope_item=[_pair(second, "p2")], marker="[Here.]"
    )
    assert text == '## Turn 2\nUser: q2\nTool fetch: {"u": 1}\n[Here.]\nAssistant: a2'


def test_dialogue_only_still_places_the_marker() -> None:
    first, _ = _session()
    text = render_observations_brief(
        _every((first,)),
        scope_item=[_pair(first, "g1")],
        marker="[Here.]",
        dialogue_only=True,
    )
    assert text == "## Turn 1\nUser: q1\n[Here.]\nAssistant: a1"
