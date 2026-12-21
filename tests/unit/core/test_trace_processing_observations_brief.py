"""render_observations_brief: a transcript of only some observations (#441), with a section
for each observation (#448).

The evidence that a judge reads as background is built from it, so these tests pin which
sections each observation brings, what their headings say, and where the scope item's
marker goes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from metis.core.trace_processing import (
    Turn,
    render_observations_brief,
    render_turns_brief,
    turns,
)
from metis.core.traces import Trace
from tests.fixtures.evidence_session import two_turn_session
from tests.fixtures.sections_session import (
    fastapi_trace,
    planner_observations,
    planner_trace,
)

if TYPE_CHECKING:
    from metis.core.traces import Observation


def _session() -> tuple[Turn, ...]:
    return turns(two_turn_session().traces)


def _turn(trace: Trace) -> Turn:
    return turns((trace,))[0]


def _pair(turn: Turn, observation_id: str) -> tuple[Turn, Observation]:
    return turn, next(o for o in turn.observations if o.id == observation_id)


def _every(selected: tuple[Turn, ...]) -> list[tuple[Turn, Observation]]:
    return [(turn, o) for turn in selected for o in turn.observations]


def _marked(turn: Turn, observation_id: str) -> str:
    return render_observations_brief(
        _every((turn,)),
        tool_results=True,
        scope_item=[_pair(turn, observation_id)],
        marker="[Here.]",
    )


TURN_1 = """\
## Turn 1

### User message (type: "SPAN", id: "r1")
- User: q1

### Observations

#### Observation (type: "GENERATION", name: "plan", id: "g1", ancestors: root, parent_id: "r1")
- System prompt: Be brief.
- Tools offered: search
    - search: Searches.
- Model: Searching.
- Model called lookup: {}

#### Observation (type: "TOOL", name: "search", id: "s1", ancestors: root, parent_id: "r1")
- Tool search: {"q": "x"}

### Assistant reply (type: "SPAN", id: "r1")
- Assistant: a1"""

TURN_2 = """\
## Turn 2

### User message (type: "SPAN", id: "r2")
- User: q2

### Observations

#### Observation (type: "TOOL", name: "fetch", id: "f2", ancestors: root, parent_id: "r2")
- Tool fetch: {"u": 1}

#### Observation (type: "SPAN", name: "group", id: "p2", ancestors: root, parent_id: "r2")
[This observation has nothing to show here.]

### Assistant reply (type: "SPAN", id: "r2")
- Assistant: a2"""

USER_MESSAGE = """\
### User message (type: "AGENT", name: "planner", id: "d1")
- User: Find two sources on X."""

PLAN = """\
#### Observation (type: "GENERATION", name: "plan", id: "g1", ancestors: root, parent_id: "d1")
- System prompt (planner): Be brief.
    Answer in English.
- Tools offered (planner): research
    - research: Asks the researcher.
- Model (planner): I'll ask the researcher."""

HAND_OFF = (
    '#### Hand-off (type: "AGENT", name: "researcher", id: "a1", ancestors: root, '
    'parent_id: "d1")'
)

HANDED_OFF = f"{HAND_OFF}\n- Handoff to researcher (from planner): find sources"

SEARCH_PLAN = """\
#### Observation (type: "GENERATION", name: "search-plan", id: "g2", \
ancestors: root › AGENT "researcher", parent_id: "a1")
- Tools offered (researcher): none
- Model (researcher): Searching."""

RETRIEVE = """\
#### Observation (type: "SPAN", name: "retrieve", id: "p1", \
ancestors: root › AGENT "researcher", parent_id: "a1")
[This observation has nothing to show here. The observations inside it have their own \
sections.]"""

SEARCH = """\
#### Observation (type: "TOOL", name: "search", id: "s2", \
ancestors: root › AGENT "researcher" › SPAN "retrieve", parent_id: "p1")
- Tool search (researcher): {"q": "X"}
- Tool result [ok]: [{"title": "A"}, {"title": "B"}]"""

RESEARCH = f"""\
{HANDED_OFF}

{SEARCH_PLAN}

{RETRIEVE}

{SEARCH}

#### Return (type: "AGENT", name: "researcher", id: "a1", ancestors: root, parent_id: "d1")
- researcher returned (to planner): Sources A and B."""

ANSWER = """\
#### Observation (type: "GENERATION", name: "answer", id: "g3", ancestors: root, parent_id: "d1")
[This observation has nothing to show here.]"""

REPLY = """\
### Assistant reply (type: "AGENT", name: "planner", id: "d1")
- Assistant: Here are two sources: A and B."""

PLANNER_TURN = (
    f"## Turn 1\n\n{USER_MESSAGE}\n\n### Observations\n\n"
    f"{PLAN}\n\n{RESEARCH}\n\n{ANSWER}\n\n{REPLY}"
)


def test_each_observation_gets_a_section_in_the_order_things_happened() -> None:
    text = render_turns_brief((_turn(planner_trace()),), tool_results=True)
    assert text == PLANNER_TURN


def test_behind_fastapi_the_request_and_its_middleware_come_first() -> None:
    text = render_turns_brief((_turn(fastapi_trace()),), tool_results=True)
    assert isinstance(text, str)
    assert text.startswith(
        "## Turn 1\n\n"
        '### User message (type: "AGENT", name: "planner", id: "d1", '
        'ancestors: root, parent_id: "r1")\n'
        "- User: Find two sources on X.\n\n"
        "### Observations\n\n"
        '#### Observation (type: "SPAN", name: "POST /chat", id: "r1")\n'
        "[This observation has nothing to show here. The observations inside it have "
        "their own sections.]\n\n"
        '#### Observation (type: "SPAN", name: "auth", id: "m1", ancestors: root, '
        'parent_id: "r1")\n'
        "[This observation has nothing to show here.]\n\n"
        '#### Observation (type: "GENERATION", name: "plan", id: "g1", '
        'ancestors: root › AGENT "planner", parent_id: "d1")\n'
    )


def test_an_evaluator_gets_no_section() -> None:
    turn = _turn(planner_trace())
    assert "e1" not in render_observations_brief(_every((turn,)))
    assert render_observations_brief([_pair(turn, "e1")]) == ""


def test_a_turn_with_only_the_dialogue_observation_has_no_observations_heading() -> (
    None
):
    first, _ = _session()
    assert render_observations_brief([_pair(first, "r1")]) == (
        "## Turn 1\n\n"
        '### User message (type: "SPAN", id: "r1")\n'
        "- User: q1\n\n"
        '### Assistant reply (type: "SPAN", id: "r1")\n'
        "- Assistant: a1"
    )


def test_a_parent_comes_first_even_after_another_section_at_the_same_moment() -> None:
    # A TOOL of the planner and the researcher's hand-off happen at the same moment, the
    # TOOL first. A SPAN with no lines inside the researcher starts then too.
    observations = planner_observations()
    researcher = observations[2]
    lookup = observations[5].model_copy(
        update={
            "id": "s1",
            "name": "lookup",
            "parent_observation_id": "d1",
            "start_time": researcher.start_time,
        }
    )
    group = observations[4].model_copy(
        update={"id": "x1", "name": "group", "start_time": researcher.start_time}
    )
    observations[2:2] = [lookup]
    observations.append(group)
    turn = _turn(Trace(id="t1", session_id="s", observations=tuple(observations)))
    headings = [
        line.split(", ancestors")[0]
        for line in render_observations_brief(_every((turn,))).splitlines()
        if line.startswith("#### ")
    ]
    assert headings[1:4] == [
        '#### Observation (type: "TOOL", name: "lookup", id: "s1"',
        '#### Hand-off (type: "AGENT", name: "researcher", id: "a1"',
        '#### Observation (type: "SPAN", name: "group", id: "x1"',
    ]


def test_an_observation_whose_parent_is_not_in_the_trace_is_a_root() -> None:
    observations = planner_observations()
    observations[1] = observations[1].model_copy(
        update={"parent_observation_id": "gone"}
    )
    turn = _turn(Trace(id="t1", session_id="s", observations=tuple(observations)))
    text = render_observations_brief([_pair(turn, "g1")])
    assert text.splitlines()[4] == (
        '#### Observation (type: "GENERATION", name: "plan", id: "g1")'
    )


def test_a_tool_description_over_several_lines_stays_inside_its_item() -> None:
    observations = planner_observations()
    described = {"name": "research", "description": "Asks the researcher.\nOnce."}
    observations[1] = observations[1].model_copy(
        update={"input": {"messages": [], "tools": [described]}}
    )
    turn = _turn(Trace(id="t1", session_id="s", observations=tuple(observations)))
    text = render_observations_brief([_pair(turn, "g1")])
    assert (
        "- Tools offered (planner): research\n"
        "    - research: Asks the researcher.\n"
        "        Once.\n"
    ) in text


def test_every_observation_gives_the_whole_transcript() -> None:
    session = _session()
    assert render_turns_brief(session) == f"{TURN_1}\n\n{TURN_2}"
    assert render_observations_brief(_every(session)) == f"{TURN_1}\n\n{TURN_2}"


def test_a_model_call_brings_its_prompt_menu_output_and_unrun_choices() -> None:
    first, _ = _session()
    assert render_observations_brief([_pair(first, "g1")]) == (
        "## Turn 1\n\n"
        "### Observations\n\n"
        '#### Observation (type: "GENERATION", name: "plan", id: "g1", '
        'ancestors: root, parent_id: "r1")\n'
        "- System prompt: Be brief.\n"
        "- Tools offered: search\n"
        "    - search: Searches.\n"
        "- Model: Searching.\n"
        "- Model called lookup: {}"
    )


def test_sections_keep_the_turns_time_order_whatever_the_selection_order() -> None:
    first, second = _session()
    selected = [_pair(first, "s1"), _pair(first, "r1"), _pair(second, "f2")]
    text = render_observations_brief(selected)
    assert [line for line in text.splitlines() if line.startswith("#")] == [
        "## Turn 1",
        '### User message (type: "SPAN", id: "r1")',
        "### Observations",
        '#### Observation (type: "TOOL", name: "search", id: "s1", ancestors: root, '
        'parent_id: "r1")',
        '### Assistant reply (type: "SPAN", id: "r1")',
        "## Turn 2",
        "### Observations",
        '#### Observation (type: "TOOL", name: "fetch", id: "f2", ancestors: root, '
        'parent_id: "r2")',
    ]


def test_a_marker_under_a_judged_turn_takes_the_place_of_all_its_sections() -> None:
    session = _session()
    first, _ = session
    text = render_observations_brief(
        _every(session),
        scope_item=_every((first,)),
        marker="[The judged turn.]",
    )
    assert text == f"## Turn 1\n\n[The judged turn.]\n\n{TURN_2}"


def test_a_judged_agents_marker_goes_under_its_hand_off_and_its_return_drops_out() -> (
    None
):
    text = _marked(_turn(planner_trace()), "a1")
    assert f"{HAND_OFF}\n[Here.]\n\n#### Observation" in text
    assert "#### Return" not in text
    assert "researcher returned" not in text
    assert 'id: "s2"' in text


def test_a_judged_dialogue_observations_marker_goes_under_the_user_message() -> None:
    text = _marked(_turn(planner_trace()), "d1")
    assert text.startswith(
        '## Turn 1\n\n### User message (type: "AGENT", name: "planner", id: "d1")\n'
        "[Here.]\n\n### Observations\n\n"
    )
    assert "### Assistant reply" not in text
    assert text.endswith(ANSWER)


def test_a_marker_takes_the_place_of_a_judged_observations_note() -> None:
    text = _marked(_turn(planner_trace()), "p1")
    assert (
        '#### Observation (type: "SPAN", name: "retrieve", id: "p1", '
        'ancestors: root › AGENT "researcher", parent_id: "a1")\n[Here.]\n\n'
    ) in text
    assert "nothing to show here. The observations inside" not in text


def _before(turn: Turn, observation_id: str) -> str:
    """The transcript without a marker, as the cumulative window prints it."""
    return render_observations_brief(
        _every((turn,)), tool_results=True, scope_item=[_pair(turn, observation_id)]
    )


def test_without_a_marker_a_leaf_shows_only_what_came_before_it() -> None:
    text = _before(_turn(planner_trace()), "g2")
    assert text == (
        f"## Turn 1\n\n{USER_MESSAGE}\n\n### Observations\n\n{PLAN}\n\n{HANDED_OFF}"
    )


def test_without_a_marker_an_agent_also_shows_the_work_it_ran() -> None:
    # The agent's output in <scope_item> came after this work, so the judge needs it to
    # see how the agent reached its output. The agent's own Return is in <scope_item>.
    text = _before(_turn(planner_trace()), "a1")
    assert text == (
        f"## Turn 1\n\n{USER_MESSAGE}\n\n### Observations\n\n{PLAN}\n\n"
        f"{SEARCH_PLAN}\n\n{RETRIEVE}\n\n{SEARCH}"
    )


def test_without_a_marker_a_span_shows_the_observations_inside_it() -> None:
    # The span has no Return section, so the work inside it is found by its parent
    # links rather than by where the span ends. The agent's Return came later.
    text = _before(_turn(planner_trace()), "p1")
    assert text == (
        f"## Turn 1\n\n{USER_MESSAGE}\n\n### Observations\n\n{PLAN}\n\n"
        f"{HANDED_OFF}\n\n{SEARCH_PLAN}\n\n{SEARCH}"
    )


def test_without_a_marker_the_dialogue_observation_shows_the_whole_turns_work() -> None:
    # Its input and output, the user's message and the reply, are in <scope_item>.
    text = _before(_turn(planner_trace()), "d1")
    assert text == f"## Turn 1\n\n### Observations\n\n{PLAN}\n\n{RESEARCH}\n\n{ANSWER}"


def test_a_scope_item_that_gives_no_lines_is_placed_by_its_start_time() -> None:
    _, second = _session()
    text = render_observations_brief(
        _every((second,)), scope_item=[_pair(second, "p2")]
    )
    assert text == TURN_2.split('\n\n#### Observation (type: "SPAN"')[0]


def test_without_user_messages_there_is_no_user_message_section() -> None:
    first, _ = _session()
    text = render_observations_brief([_pair(first, "r1")], user_messages=False)
    assert text == (
        '## Turn 1\n\n### Assistant reply (type: "SPAN", id: "r1")\n- Assistant: a1'
    )


def test_dialogue_only_keeps_the_flat_layout() -> None:
    session = _session()
    assert render_turns_brief(session, dialogue_only=True) == (
        "## Turn 1\nUser: q1\nAssistant: a1\n\n## Turn 2\nUser: q2\nAssistant: a2"
    )


def test_dialogue_only_still_places_the_marker() -> None:
    first, _ = _session()
    text = render_observations_brief(
        _every((first,)),
        scope_item=[_pair(first, "g1")],
        marker="[Here.]",
        dialogue_only=True,
    )
    assert text == "## Turn 1\nUser: q1\n[Here.]\nAssistant: a1"
