"""Shared definitions for grading scopes: which part of a session each grader result is about.

A grader declares its scopes in ``taxonomy.scopes``, and ``Grader.scope`` is the one set
for a criterion. ``SCOPE_DEFINITIONS[grader.scope]`` holds what to tell the judge about that
scope, the evidence windows it allows, the trace processor function that selects each scope
item, and the one that renders it. A grader judges each scope item and returns one result
for each. ``render_evidence_brief`` renders the evidence for a scope item: the rest of the
session that ``Grader.evidence_window`` lets the judge read as background.

The ``*Args`` classes here are the settings a scope reads. A grader's args model inherits the
ones for its declared scopes, as ``SCOPE_SETTINGS`` lists, and ``Grader`` checks that they
match. The session and observation scopes have no settings, so they have no entry there.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field

from metis.core.trace_processing import (
    FileInput,
    Problem,
    render_artifact_detailed,
    render_observation_detailed,
    render_observations_brief,
    render_turns_brief,
    select_by_artifact,
    select_by_observation,
    select_by_turn,
    select_by_window,
    select_session,
    turns,
)
from metis.library.taxonomy import EvidenceWindow, Scope
from metis.library.text import NonEmptyText  # noqa: TC001 — a Pydantic field type

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from metis.core.trace_processing import Turn
    from metis.core.traces import GradingInput, Observation


class TraceArgs(BaseModel):
    """The setting of the ``trace`` scope."""

    turn: Literal["each", "last"] = "each"
    """``each`` judges every recorded turn, each on its own. ``last`` judges only the final
    recorded turn."""


class SubsessionArgs(BaseModel):
    """The settings of the ``subsession`` scope."""

    turn: Literal["each", "last"] = "each"
    """The recorded turn each subsession ends at: ``each`` recorded turn, or only the ``last``
    one."""
    window: int | None = Field(default=None, ge=1, strict=True)
    """How many recorded turns one subsession holds: its end turn and the recorded turns just
    before it. ``None`` holds every recorded turn before it, so the judge has the whole
    conversation so far. The recorded turns before the subsession are not shown to the judge."""


class ArtifactArgs(BaseModel):
    """The setting of the ``artifact`` scope."""

    artifact: NonEmptyText | None = None
    """The name of the file to judge. When the target revised the file, the judge reads the
    latest version."""


SCOPE_SETTINGS: dict[Scope, type[BaseModel]] = {
    Scope.TRACE: TraceArgs,
    Scope.SUBSESSION: SubsessionArgs,
    Scope.ARTIFACT: ArtifactArgs,
}
"""The settings class that a grader's args model inherits for each scope it declares. A scope
with no settings has no entry, so a grader that declares it inherits nothing for it."""


EVIDENCE_WINDOW_DEFINITIONS: frozenset[EvidenceWindow] = frozenset(EvidenceWindow)
"""Every evidence window value is valid. Which windows a scope allows, and what each one
shows there, is per scope: ``ScopeDefinition.windows`` and ``render_evidence_brief``."""


@dataclass(frozen=True)
class ScopeDefinition:
    """What the judge is told about one scope, the evidence windows it allows, the trace
    processor function that selects each scope item, and the one that renders it.

    In ``instructions``, and in every prompt a grader sends the judge, "turn" means a
    **recorded turn** (``GLOSSARY.md``): one trace, shown to the judge under a ``## Turn N``
    heading. The judge never sees the glossary, so the prompts keep the word the transcript
    uses. Do not write "recorded turn" in a prompt, and never mean a simulated turn there.

    The judge sees the scope item inside ``<scope_item>`` tags and the evidence inside
    ``<evidence>`` tags, so the prompts call each part by its tag, and "the evidence" never
    means the part being graded.
    """

    instructions: Callable[[str], str]
    """What the judge is told about the scope, from the scope item's label, so that it can
    name the scope item's turn."""
    windows: frozenset[EvidenceWindow]
    """The evidence windows this scope allows. ``Grader`` rejects any other."""
    select: Callable[[GradingInput, Any], Mapping[str, Any] | Problem]
    render: Callable[[Any], str | FileInput | Problem]


_BACKGROUND = "Use <evidence>, when it is given, only as background. Do not judge it."


def _turn_of(label: str) -> str:
    """The turn a label names, such as ``Turn 3`` for ``turn:3`` or
    ``turn:3/observation:<id>``, and the last turn for ``turns:2-4``."""
    first = label.split("/", 1)[0]
    number = first.rsplit("-", 1)[-1] if first.startswith("turns:") else first
    return f"Turn {number.rsplit(':', 1)[-1]}"


def _file_of(label: str) -> str:
    return label.removeprefix("artifact:")


SCOPE_DEFINITIONS: dict[Scope, ScopeDefinition] = {
    Scope.TRACE: ScopeDefinition(
        instructions=lambda label: (
            f"Judge {_turn_of(label)} inside <scope_item>: the user's message, what the "
            f"assistant did, and its reply. {_BACKGROUND}"
        ),
        windows=frozenset(EvidenceWindow),
        select=lambda input, args: select_by_turn(
            turns(input.traces), last_only=args.turn == "last"
        ),
        render=lambda turn: render_turns_brief(turn, tool_results=True),
    ),
    Scope.SUBSESSION: ScopeDefinition(
        instructions=lambda label: (
            f"Judge the assistant's reply in {_turn_of(label)}, the LAST turn inside "
            "<scope_item>. Use the earlier turns only as context for that reply. Do not "
            "judge the earlier replies."
        ),
        windows=frozenset({EvidenceWindow.FULL}),
        select=lambda input, args: select_by_window(
            turns(input.traces), args.window, last_only=args.turn == "last"
        ),
        render=lambda window: render_turns_brief(window, tool_results=True),
    ),
    Scope.SESSION: ScopeDefinition(
        instructions=lambda _: (
            "Judge the whole conversation inside <scope_item> as one unit. Read every turn "
            "before you decide. In your reason, name the turns that support the judgment."
        ),
        windows=frozenset({EvidenceWindow.FULL}),
        select=lambda input, _: select_session(turns(input.traces)),
        render=lambda session: render_turns_brief(session, tool_results=True),
    ),
    Scope.ARTIFACT: ScopeDefinition(
        instructions=lambda label: (
            f"Judge only the attached file {_file_of(label)} inside <scope_item>. "
            f"{_BACKGROUND}"
        ),
        windows=frozenset({EvidenceWindow.FULL}),
        select=lambda input, args: select_by_artifact(input, args.artifact),
        render=render_artifact_detailed,
    ),
    Scope.OBSERVATION: ScopeDefinition(
        instructions=lambda label: (
            f"Judge only the one observation from {_turn_of(label)} inside <scope_item>, "
            "from what it received and what it returned. It is one observation of a "
            f"larger conversation. {_BACKGROUND}"
        ),
        windows=frozenset(EvidenceWindow),
        select=lambda input, _: select_by_observation(turns(input.traces)),
        render=render_observation_detailed,
    ),
}


def render_evidence_brief(
    input: GradingInput,
    scope: Scope,
    selected: Any,
    window: EvidenceWindow,
    **options: Any,
) -> str:
    """The evidence for one scope item: what the evidence window shows of the rest of the
    session, as ``render_observations_brief`` prints it.

    - *input*: the session being graded.
    - *scope*: the grader's scope, which says what ``selected`` is.
    - *selected*: the scope item, as the scope's ``select`` function returned it.
    - *window*: the grader's evidence window, which must be one that the scope allows.
    - *options*: the grader's own display options for ``render_observations_brief``, such
      as ``dialogue_only``, so the evidence is printed the same way as the scope item.
      ``tool_results`` is on unless the grader turns it off, as in the scope renders.

    The evidence is never empty. Where there is no transcript to show, it is one marker line
    that tells the judge what it can see. What each window shows:

    - *single*: the marker line "[Only the scope item is shown. The rest of the session is
      not.]"
    - *cumulative*: at the ``trace`` scope, every earlier turn, or the marker line "[There
      are no turns before the scope item.]" for the first turn. At the ``observation``
      scope, every earlier turn, and the judged turn up to where the judged observation
      starts.
    - *full*: at the ``trace`` and ``observation`` scopes, the whole session, with a marker
      line in place of the scope item. At the ``session`` scope, the marker line "[The whole
      session is shown in <scope_item>.]", because the scope item already holds all of it.
      At the ``artifact`` scope, the whole conversation, with no marker, or the marker
      line "[The session has no conversation.]" when there is none.

    It raises ``ValueError`` in three cases:

    - *A window the scope does not allow*, as ``ScopeDefinition.windows`` lists.
    - *The ``subsession`` scope*, which builds no evidence. Its scope item already holds the
      turns before it, and the ``trace`` scope with the ``cumulative`` window replaces it
      (#437).
    - *A scope item that is a ``Problem``*, because the judge is not called for it. Build
      the evidence after checking for a ``Problem``.
    """
    allowed = SCOPE_DEFINITIONS[scope].windows
    if window not in allowed:
        raise ValueError(
            f"The {scope.value} scope does not allow the {window.value} evidence window; "
            f"it allows {sorted(w.value for w in allowed)}."
        )
    if scope == Scope.SUBSESSION:
        raise ValueError("The subsession scope builds no evidence.")
    if isinstance(selected, Problem):
        raise ValueError(
            "A scope item that is a Problem has no evidence, because the judge is not "
            "called for it."
        )
    if scope == Scope.SESSION:
        # The full window shows the whole session, and the scope item already holds all of
        # it. Printing it again here would show the judge every turn twice.
        return "[The whole session is shown in <scope_item>.]"
    if window == EvidenceWindow.SINGLE:
        # The single window shows the judge only the scope item.
        return "[Only the scope item is shown. The rest of the session is not.]"
    options.setdefault("tool_results", True)
    session = turns(input.traces)
    every = _observations_of(session)
    if scope == Scope.ARTIFACT:
        conversation = render_observations_brief(every, **options)
        return conversation or "[The session has no conversation.]"
    if scope == Scope.TRACE:
        (judged,) = selected
        scope_item = _observations_of((session[judged.index],))
        marker = "[The judged turn, shown in <scope_item>.]"
    else:
        judged, observation = selected
        scope_item = [(session[judged.index], observation)]
        marker = "[The judged observation, shown in <scope_item>.]"
    if window == EvidenceWindow.CUMULATIVE:
        upto = _observations_of(session[: judged.index + 1])
        earlier = render_observations_brief(upto, scope_item=scope_item, **options)
        # The first turn of the session has nothing before it.
        return earlier or "[There are no turns before the scope item.]"
    return render_observations_brief(
        every, scope_item=scope_item, marker=marker, **options
    )


def _observations_of(selected: Sequence[Turn]) -> list[tuple[Turn, Observation]]:
    return [
        (turn, observation) for turn in selected for observation in turn.observations
    ]
