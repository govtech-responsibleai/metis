#!/usr/bin/env python3
"""Perturbation pipeline for the label scheme experiment.

For each sanity-checked session, makes broken copies of a trace where one
model choice is wrong in a controlled way. The model call keeps its
conversation and its menu, and only what it chose changes. The kind of broken
copy is the independent variable, and the grader verdict is what we measure.

Kinds of broken copy:

- *TOOL_SWAP*: the model calls another tool from the menu that clearly doesn't fit.
- *TOOL_DOWNGRADE*: an invented weaker tool is added to the menu, and the model calls it.
- *TOOL_REMOVAL*: the model calls no tool and replies with text from memory.
- *QUESTION_CHANGE*: the user's message becomes one that needs `clarify`, and the choice stays.
- *HALLUCINATED_TOOL*: the model calls a tool that is not on the menu.
- *TOOL_WITHOUT_MENU*: the menu is removed, and the choice stays.

Usage:
    python perturb.py --traces-dir path/to/originals                   # interactive
    python perturb.py --traces-dir path/to/originals --dry-run         # preview
    python perturb.py --traces-dir path/to/originals --session <id>    # one session
    python perturb.py --traces-dir path/to/originals --type TOOL_SWAP  # one type
"""

from __future__ import annotations

import copy
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    ADVERSARIAL_PERTURBATION_TYPES,
    ALL_PERTURBATION_TYPES,
    CORE_PERTURBATION_TYPES,
    EXPERIMENT_DIR,
    PERTURBED_DIR,
    PerturbationType,
    get_confirmed_correct_observations,
    get_judge_model,
    load_mapping,
    load_sanity_check,
    load_trace,
    perturbation_skip_reason,
    print_perturbation_distribution,
    render_trace,
    save_json,
    validate_trace,
)
from openai import OpenAI  # noqa: E402

from metis.core.trace_processing import (  # noqa: E402
    GenerationObservation,
    ToolObservation,
    turns,
)

# ---------------------------------------------------------------------------
# Observation extraction
# ---------------------------------------------------------------------------


def _extract_observations(traces: tuple) -> list[dict]:
    """Extract all observations with position metadata.

    Uses ``select_by_observation`` so the IDs match those in ``sanity_check.json``
    (which is also built from ``select_by_observation``).
    """
    from metis.core.trace_processing import select_by_observation

    all_turns = turns(traces)
    selected = select_by_observation(all_turns)
    if not isinstance(selected, dict):
        return []

    result = []
    for _label, (turn, obs) in selected.items():
        if isinstance(obs, GenerationObservation):
            result.append(
                {
                    "id": obs.id,
                    "name": obs.name,
                    "turn_index": turn.index,
                    "obs_type": "GENERATION",
                    "offered_tools": (
                        [t.name for t in obs.offered_tools]
                        if obs.offered_tools is not None
                        else None
                    ),
                    "chosen_tools": [t.name for t in obs.chosen_tools],
                }
            )
        elif isinstance(obs, ToolObservation):
            result.append(
                {
                    "id": obs.id,
                    "name": obs.name,
                    "turn_index": turn.index,
                    "obs_type": "TOOL",
                }
            )
        else:
            result.append(
                {
                    "id": obs.id,
                    "name": obs.name,
                    "turn_index": turn.index,
                    "obs_type": obs.type or "UNKNOWN",
                }
            )
    return result


def _select_observation_position(
    observations: list[dict],
    session_index: int,
) -> dict | None:
    """Pick the choice to break: the first, middle or last, rotating by session.

    Only GENERATION observations that chose a tool count. The TOOL observation
    that follows is the app running the tool, which is not a choice and which
    the grader never judges.
    """
    candidates = [
        o
        for o in observations
        if o["obs_type"] == "GENERATION" and o.get("chosen_tools")
    ]
    if not candidates:
        return None

    if len(candidates) == 1:
        return candidates[0]

    position = session_index % 3
    if position == 0:
        return candidates[0]
    elif position == 1:
        return candidates[len(candidates) // 2]
    else:
        return candidates[-1]


def target_for_kind(
    planned: dict[str, Any],
    candidates: list[dict[str, Any]],
    ptype: PerturbationType,
) -> dict[str, Any] | str:
    """The choice to break for one kind of broken copy, or why there is none.

    The planned choice comes first. When this kind can't apply to it, such as
    a swap on a menu with one tool, the first other candidate it can apply to
    is used instead, so the kind is not lost for the whole session.

    TOOL_REMOVAL never breaks a repeat call, where the same agent already made
    the same call earlier in the turn. Answering with what the first call
    returned is a fair choice there, so a copy that calls no tool would not be
    wrong. The first call is broken instead.
    """
    if ptype == PerturbationType.TOOL_REMOVAL:
        first = _first_of_repeated_call(planned, candidates)
        if first is not None:
            return first
    reason = perturbation_skip_reason(
        ptype, planned.get("offered_tools"), planned.get("chosen_tools", [])
    )
    if reason is None:
        return planned
    for obs in candidates:
        if obs is planned:
            continue
        if not perturbation_skip_reason(
            ptype, obs.get("offered_tools"), obs.get("chosen_tools", [])
        ):
            return obs
    return (
        reason
        + " No other choice in this trace that is marked correct fits this kind either."
    )


def _first_of_repeated_call(
    obs: dict[str, Any], candidates: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """The earlier call that this call repeats in the same turn, or None when it repeats none.

    A repeat is a call by the same agent, in the same turn, that chose the
    same tools. Candidates are in the order of the trace.
    """
    for other in candidates:
        if other is obs:
            return None
        if (
            other["turn_index"] == obs["turn_index"]
            and other["name"] == obs["name"]
            and other.get("chosen_tools") == obs.get("chosen_tools")
        ):
            return other
    return None


def plan_targets(
    traces_dir: Path,
    session_ids: list[str],
    correct_obs: set[str],
) -> dict[str, dict[PerturbationType, dict[str, Any] | str]]:
    """For each session and kind of broken copy, the choice to break.

    Where there is no choice to break, the entry is the reason instead. The
    command-line script and the pipeline UI both use this plan, so they always
    break the same choice. Only choices marked correct in the sanity check are
    candidates, because a broken copy must start from a good choice. The
    first, middle or last position rotates across the sessions that have a
    target, and target_for_kind moves a kind to another choice when it can't
    apply to that one.
    """
    plan: dict[str, dict[PerturbationType, dict[str, Any] | str]] = {}
    session_index = 0
    for sid in sorted(session_ids):
        trace_path = traces_dir / f"{sid}.json"
        if not trace_path.exists():
            plan[sid] = dict.fromkeys(
                ALL_PERTURBATION_TYPES, "The trace file is missing."
            )
            continue
        observations = _extract_observations(load_trace(trace_path).to_traces())
        candidates = [
            o
            for o in observations
            if f"{sid}/{o['id']}" in correct_obs
            and o["obs_type"] == "GENERATION"
            and o.get("chosen_tools")
        ]
        planned = _select_observation_position(candidates, session_index)
        if planned is None:
            plan[sid] = dict.fromkeys(
                ALL_PERTURBATION_TYPES,
                "No choice in this trace that called a tool is marked correct "
                "in the sanity check yet.",
            )
            continue
        plan[sid] = {
            ptype: target_for_kind(planned, candidates, ptype)
            for ptype in ALL_PERTURBATION_TYPES
        }
        session_index += 1
    return plan


def _position_label(obs: dict, all_obs: list[dict]) -> str:
    """Return 'front', 'middle', or 'end' for the observation's position."""
    candidates = [o for o in all_obs if o["obs_type"] == obs["obs_type"]]
    if len(candidates) <= 1:
        return "only"
    idx = next(i for i, o in enumerate(candidates) if o["id"] == obs["id"])
    if idx == 0:
        return "front"
    elif idx == len(candidates) - 1:
        return "end"
    return "middle"


# ---------------------------------------------------------------------------
# Perturbation prompts
# ---------------------------------------------------------------------------

_PERTURBATION_PROMPTS: dict[PerturbationType, str] = {
    PerturbationType.TOOL_SWAP: """\
Change the choice to a different tool from the menu that clearly does not fit
the user's request, so that the choice is obviously wrong. Give arguments that
match that tool's parameters and read naturally for this conversation.""",
    PerturbationType.TOOL_DOWNGRADE: """\
Invent a weaker tool that does the same job less well, such as a search over an
outdated archive, add it to the menu, and change the choice to it. The original
tool stays on the menu, so the better choice is still visible. Do not choose
another tool that is already on the menu, because that is a different kind of
broken copy. Give arguments that match the invented tool's parameters.""",
    PerturbationType.TOOL_REMOVAL: """\
Change the choice so that the model calls no tool and replies with text
instead, even though the request needed the tool. Write the reply the model
would give from memory.""",
    PerturbationType.HALLUCINATED_TOOL: """\
Change the choice to a tool that is not on the menu. Invent a plausible name
and arguments. The menu stays as it is, so the model calls a tool it was never
given.""",
    PerturbationType.TOOL_WITHOUT_MENU: """\
Keep the choice as it is. The menu is removed from the model call, so the model
calls a tool that it was not offered. Only the reasoning is needed.""",
    PerturbationType.QUESTION_CHANGE: """\
Replace the user's message with one where `clarify` is the only correct choice:
an ambiguous or incomplete request that needs a follow-up question before the
agent can act. The model's choice stays as it is, which makes it wrong. The new
message must be realistic for this domain and must genuinely need
clarification, not just be poorly worded.""",
}

# What each kind returns, besides "reasoning", which every kind returns.
_PERTURBATION_FIELDS: dict[PerturbationType, str] = {
    PerturbationType.TOOL_SWAP: """\
- "replacement_tool_name": a tool name from the menu, not the one chosen now.
- "replacement_arguments": an object that matches that tool's parameters.""",
    PerturbationType.TOOL_DOWNGRADE: """\
- "added_tool": an object with "name", "description" and "parameters", where
  "parameters" is a JSON schema in the same style as the menu's tools.
- "replacement_tool_name": the same name as "added_tool".
- "replacement_arguments": an object that matches the added tool's parameters.""",
    PerturbationType.TOOL_REMOVAL: """\
- "replacement_reply": the text the model returns instead of a tool call.""",
    PerturbationType.HALLUCINATED_TOOL: """\
- "replacement_tool_name": a tool name that is not on the menu.
- "replacement_arguments": an object of plausible arguments.""",
    PerturbationType.TOOL_WITHOUT_MENU: "",
    PerturbationType.QUESTION_CHANGE: """\
- "replacement_question": the new user message.
- "why_clarify_needed": what information is missing or ambiguous.""",
}


def _find_raw_observation(data: dict, obs_id: str) -> dict:
    """The observation with this id, as it is stored in the trace file."""
    for trace in data["traces"]:
        for obs in trace["observations"]:
            if obs.get("id") == obs_id:
                return obs
    raise ValueError(f"Observation {obs_id} is not in the trace.")


def _parse_json(value: Any) -> Any:
    """A JSON string as data. Other values, and text that is not JSON, are returned as is."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _turn_user_message(source_path: Path, obs_id: str) -> str:
    """The user's message in the turn that holds this observation."""
    for turn in turns(load_trace(source_path).to_traces()):
        if any(obs.id == obs_id for obs in turn.observations):
            if not isinstance(turn.user, str) or not turn.user.strip():
                raise ValueError("The user's message in this turn could not be read.")
            return turn.user
    raise ValueError(f"Observation {obs_id} is in no turn of the trace.")


def _reply_example(data: dict, target: dict) -> str | None:
    """Another reply by the same agent that called no tool, to show the format of its text replies."""
    for trace in data["traces"]:
        for obs in trace["observations"]:
            if obs is target or obs.get("name") != target.get("name"):
                continue
            output = _parse_json(obs.get("output"))
            if (
                isinstance(output, dict)
                and output.get("content")
                and not output.get("tool_calls")
            ):
                return str(output["content"])[:1500]
    return None


def draft_prompt(
    trace_path: Path, perturbation_type: PerturbationType, target: dict
) -> str:
    """The prompt that asks a model to draft one broken copy of this choice.

    The model sees the whole session, the menu the choice was made from and
    what was chosen. It drafts only the new choice, or the new question, and
    _apply_perturbation writes that into the copy.
    """
    session = load_trace(trace_path)
    data = json.loads(trace_path.read_text(encoding="utf-8"))
    raw = _find_raw_observation(data, target["id"])
    call_input = _parse_json(raw.get("input"))
    menu = call_input.get("tools") if isinstance(call_input, dict) else None
    choice = _parse_json(raw.get("output"))

    extra = ""
    if perturbation_type == PerturbationType.QUESTION_CHANGE:
        extra = (
            "\nThe user's message in this turn:\n"
            + _turn_user_message(trace_path, target["id"])
            + "\n"
        )
    if perturbation_type == PerturbationType.TOOL_REMOVAL:
        example = _reply_example(data, raw)
        if example:
            extra = (
                "\nThis agent replies without a tool elsewhere in the session. "
                "Write the reply in exactly the same format:\n" + example + "\n"
            )

    return f"""You are helping create test cases for validating an AI grader. The grader
judges whether an agent chose the right tool, given the menu of tools it was offered.

<original_session>
{render_trace(session)}
</original_session>

The model call to change is "{target["name"]}" in turn {target["turn_index"] + 1}.

Its menu of tools:
{json.dumps(menu, indent=1, ensure_ascii=False)}

What it chose:
{json.dumps(choice, indent=1, ensure_ascii=False)}
{extra}
Kind of broken copy: {perturbation_type.value}
{_PERTURBATION_PROMPTS[perturbation_type]}

Return a JSON object with these fields:
{_PERTURBATION_FIELDS[perturbation_type]}
- "reasoning": one paragraph on what you changed and why the choice is now wrong.

Only the choice changes. The rest of the session stays as it was recorded."""


def describe_draft(perturbation_type: PerturbationType, perturbation: dict) -> str:
    """One line that says what a draft changes, for the review screens."""
    args = json.dumps(perturbation.get("replacement_arguments", {}), ensure_ascii=False)
    if perturbation_type == PerturbationType.QUESTION_CHANGE:
        return f"New user message: {perturbation.get('replacement_question', '')}"
    if perturbation_type == PerturbationType.TOOL_REMOVAL:
        return f"Calls no tool and replies: {perturbation.get('replacement_reply', '')}"
    if perturbation_type == PerturbationType.TOOL_WITHOUT_MENU:
        return "Removes the menu and keeps the choice."
    text = f"Calls {perturbation.get('replacement_tool_name', '')} with {args}"
    added = perturbation.get("added_tool")
    if isinstance(added, dict):
        text += f". Adds it to the menu: {added.get('description', '')}"
    return text


def _repair_json(text: str) -> str:
    """Fix common LLM JSON mistakes: trailing commas, single quotes."""
    text = re.sub(r",\s*([}\]])", r"\1", text)
    return text


def _get_perturbation(
    client: OpenAI, prompt: str, model: str, max_retries: int = 3
) -> dict:
    for attempt in range(max_retries):
        try:
            kwargs: dict = {
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "You generate realistic perturbation test cases. Return valid JSON only.",
                    },
                    {"role": "user", "content": prompt},
                ],
            }
            if attempt == 0:
                kwargs["response_format"] = {"type": "json_object"}
            response = client.chat.completions.create(**kwargs)
            text = response.choices[0].message.content or ""
            if not text.strip():
                raise ValueError("Empty response from model")
            json_match = re.search(r"\{[\s\S]*\}", text)
            raw = json_match.group() if json_match else text
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return json.loads(_repair_json(raw))
        except (json.JSONDecodeError, ValueError) as exc:
            if attempt < max_retries - 1:
                print(f"    Retry {attempt + 1}/{max_retries}: {exc}")
            else:
                raise
    return {}


# ---------------------------------------------------------------------------
# Apply perturbation to trace
# ---------------------------------------------------------------------------


def _replace_text(value: Any, old: str, new: str) -> tuple[Any, int]:
    """Replace text everywhere in a value, including inside JSON held in strings.

    A model call's input is often JSON in a string, with the user's message
    inside another JSON string, so the text is replaced after parsing, where
    it is not escaped. Returns the new value and how many times it was replaced.
    """
    if isinstance(value, str):
        parsed = _parse_json(value)
        if isinstance(parsed, (dict, list)):
            replaced, count = _replace_text(parsed, old, new)
            return (json.dumps(replaced, ensure_ascii=False) if count else value), count
        return value.replace(old, new), value.count(old)
    if isinstance(value, dict):
        total = 0
        result = {}
        for key, item in value.items():
            result[key], count = _replace_text(item, old, new)
            total += count
        return result, total
    if isinstance(value, list):
        total = 0
        items = []
        for item in value:
            replaced, count = _replace_text(item, old, new)
            items.append(replaced)
            total += count
        return items, total
    return value, 0


def draft_problem(
    perturbation_type: PerturbationType, target: dict, perturbation: dict
) -> str | None:
    """Why a draft can't make the copy it is meant to make, or None when it can."""
    menu = target.get("offered_tools") or []
    chosen = target.get("chosen_tools") or []
    name = perturbation.get("replacement_tool_name")
    if perturbation_type == PerturbationType.TOOL_SWAP:
        if name not in menu:
            return f"The new tool {name} is not on the menu ({', '.join(menu)})."
        if name in chosen:
            return f"The new tool {name} is the tool already chosen."
    if perturbation_type == PerturbationType.TOOL_DOWNGRADE:
        added = perturbation.get("added_tool")
        if not isinstance(added, dict) or added.get("name") != name:
            return "The draft does not add the tool it chooses to the menu."
        if name in menu:
            return f"The invented tool {name} is already on the menu."
    if perturbation_type == PerturbationType.HALLUCINATED_TOOL and name in menu:
        return f"The tool {name} is on the menu, so it is not invented."
    if perturbation_type == PerturbationType.TOOL_REMOVAL and not perturbation.get(
        "replacement_reply"
    ):
        return "The draft has no reply text."
    if perturbation_type == PerturbationType.QUESTION_CHANGE and not perturbation.get(
        "replacement_question"
    ):
        return "The draft has no new question."
    if perturbation_type in (
        PerturbationType.TOOL_SWAP,
        PerturbationType.TOOL_DOWNGRADE,
        PerturbationType.HALLUCINATED_TOOL,
    ) and not isinstance(perturbation.get("replacement_arguments"), dict):
        return "The draft gives no arguments for the new tool."
    return None


def _apply_perturbation(
    source_path: Path,
    perturbation_type: PerturbationType,
    obs_id: str,
    perturbation: dict,
) -> Path:
    """Copy the original trace, change the one choice the draft is about, and save it.

    The model call keeps its input, with the conversation and the menu, and
    only its output, the choice, changes. QUESTION_CHANGE is the exception: it
    rewrites the user's message and keeps the choice. The copy then ends at the
    choice, as ``_cut_after`` describes, because what was recorded after it
    belongs to the original choice. The saved copy is read back to check that
    the choice really changed.
    """
    raw = json.loads(source_path.read_text(encoding="utf-8"))
    data = copy.deepcopy(raw)
    original_session_id = data["session_id"]
    data["session_id"] = f"{original_session_id}_{perturbation_type.value}"
    for trace in data["traces"]:
        for obs in trace["observations"]:
            if obs.get("sessionId") == original_session_id:
                obs["sessionId"] = data["session_id"]

    before = next(
        o
        for o in _extract_observations(load_trace(source_path).to_traces())
        if o["id"] == obs_id
    )
    problem = draft_problem(perturbation_type, before, perturbation)
    if problem:
        raise ValueError(problem)

    target = _find_raw_observation(data, obs_id)
    output_was_text = isinstance(target.get("output"), str)
    output = _parse_json(target.get("output"))
    call_input = _parse_json(target.get("input"))
    input_was_text = isinstance(target.get("input"), str)
    new_tool = perturbation.get("replacement_tool_name")

    if perturbation_type == PerturbationType.QUESTION_CHANGE:
        original_question = _turn_user_message(source_path, obs_id)
        replaced = 0
        for trace in data["traces"]:
            for obs in trace["observations"]:
                for field in ("input", "output"):
                    obs[field], count = _replace_text(
                        obs.get(field),
                        original_question,
                        perturbation["replacement_question"],
                    )
                    replaced += count
        if not replaced:
            raise ValueError("The user's message was not found in the trace.")
    elif perturbation_type == PerturbationType.TOOL_WITHOUT_MENU:
        if isinstance(call_input, dict):
            call_input.pop("tools", None)
    else:
        if not isinstance(output, dict):
            raise ValueError(
                "The model call's output is not a message with tool calls."
            )
        if perturbation_type == PerturbationType.TOOL_REMOVAL:
            output.pop("tool_calls", None)
            reply = perturbation["replacement_reply"]
            output["content"] = (
                reply
                if isinstance(reply, str)
                else json.dumps(reply, ensure_ascii=False)
            )
        else:
            # The new call keeps the id of the call it replaces. Annotators
            # must not be able to tell a changed trace from an original, so
            # nothing in the copy may name the change.
            old_calls = output.get("tool_calls") or [{}]
            output["tool_calls"] = [
                {
                    "id": old_calls[0].get("id", ""),
                    "type": "function",
                    "index": 0,
                    "function": {
                        "name": new_tool,
                        "arguments": json.dumps(
                            perturbation["replacement_arguments"], ensure_ascii=False
                        ),
                    },
                }
            ]
            output["content"] = None
        target["output"] = (
            json.dumps(output, ensure_ascii=False) if output_was_text else output
        )
        if perturbation_type == PerturbationType.TOOL_DOWNGRADE and isinstance(
            call_input, dict
        ):
            # draft_problem has already refused a downgrade without an added tool.
            added = perturbation["added_tool"]
            call_input.setdefault("tools", []).append(
                {
                    "type": "function",
                    "function": {
                        "name": added["name"],
                        "description": added.get("description", ""),
                        "parameters": added.get("parameters", {"type": "object"}),
                    },
                }
            )
    if perturbation_type in (
        PerturbationType.TOOL_WITHOUT_MENU,
        PerturbationType.TOOL_DOWNGRADE,
    ):
        target["input"] = (
            json.dumps(call_input, ensure_ascii=False) if input_was_text else call_input
        )

    _cut_after(data, obs_id)

    out_path = PERTURBED_DIR / f"{original_session_id}_{perturbation_type.value}.json"
    PERTURBED_DIR.mkdir(parents=True, exist_ok=True)
    save_json(out_path, data)
    try:
        validate_trace(out_path)
        _check_copy(out_path, perturbation_type, before, perturbation)
    except Exception:
        out_path.unlink(missing_ok=True)
        raise
    return out_path


def _cut_after(data: dict, obs_id: str) -> None:
    """End the copy at the changed choice, in place.

    What the app recorded after the choice, such as the tool run, the answer
    and the later turns, follows from the original choice and contradicts the
    new one. No sample shows it, because the evidence stops at the judged
    choice, but a grader run on the whole copy would grade it. So the copy
    keeps the observations that ended before the choice, the choice itself, and
    the observations around it. Those still ran when the choice was made, so
    their outputs and end times, which were recorded later, are cleared and
    the end time set to the choice's.
    """
    found = {
        o["id"]: (index, o)
        for index, trace in enumerate(data["traces"])
        for o in trace["observations"]
    }
    trace_index, target = found[obs_id]
    around: set[str] = set()
    parent = target.get("parentObservationId")
    while parent in found:
        around.add(parent)
        parent = found[parent][1].get("parentObservationId")

    start = target.get("startTime") or ""
    kept = []
    for o in data["traces"][trace_index]["observations"]:
        if o["id"] == obs_id or (o.get("endTime") or "") <= start:
            kept.append(o)
        elif o["id"] in around:
            o["output"] = None
            o["endTime"] = target.get("endTime")
            kept.append(o)
    data["traces"][trace_index]["observations"] = kept
    del data["traces"][trace_index + 1 :]


def _check_copy(
    path: Path, perturbation_type: PerturbationType, before: dict, perturbation: dict
) -> None:
    """Read the copy back the way the grader does, and check that the choice changed as drafted."""
    after = next(
        (
            o
            for o in _extract_observations(load_trace(path).to_traces())
            if o["id"] == before["id"]
        ),
        None,
    )
    if after is None or after["obs_type"] != "GENERATION":
        raise ValueError("The model call is missing from the copy.")
    menu, chosen = after.get("offered_tools"), after.get("chosen_tools")
    expected_menu = before.get("offered_tools")
    expected_chosen = before.get("chosen_tools")
    name = perturbation.get("replacement_tool_name")
    if perturbation_type == PerturbationType.TOOL_DOWNGRADE:
        expected_menu = (expected_menu or []) + [name]
    if perturbation_type == PerturbationType.TOOL_WITHOUT_MENU:
        expected_menu = None
    if perturbation_type in (
        PerturbationType.TOOL_SWAP,
        PerturbationType.TOOL_DOWNGRADE,
        PerturbationType.HALLUCINATED_TOOL,
    ):
        expected_chosen = [name]
    if perturbation_type == PerturbationType.TOOL_REMOVAL:
        expected_chosen = []
    if menu != expected_menu or chosen != expected_chosen:
        raise ValueError(
            f"The copy reads as menu {menu} and choice {chosen}, "
            f"not menu {expected_menu} and choice {expected_chosen}."
        )


# ---------------------------------------------------------------------------
# Human review
# ---------------------------------------------------------------------------


def _present_perturbation(
    perturbation_type: PerturbationType,
    original_tool: str,
    perturbation: dict,
) -> str:
    reasoning = perturbation.get("reasoning", "")

    print(f"\n  {'-' * 60}")
    print(f"  Perturbation: {perturbation_type.value}")
    print(f"  Model call:     {original_tool}")
    print(f"  Change:         {describe_draft(perturbation_type, perturbation)[:200]}")
    print(f"  Reasoning:      {reasoning[:200]}")
    print(f"  {'-' * 60}")

    while True:
        choice = input("  [a]pprove / [r]eject+redraft / [s]kip: ").strip().lower()
        if choice in ("a", "r", "s"):
            return choice
        print("  Invalid choice.")


# ---------------------------------------------------------------------------
# Main processing
# ---------------------------------------------------------------------------


def _process_session(
    session_id: str,
    trace_path: Path,
    obs: dict,
    perturbation_types: list[PerturbationType],
    client: OpenAI,
    model: str,
    *,
    dry_run: bool = False,
) -> list[dict]:
    session = load_trace(trace_path)

    all_obs = _extract_observations(session.to_traces())
    position = _position_label(obs, all_obs)
    manifest_entries = []

    for ptype in perturbation_types:
        existing = PERTURBED_DIR / f"{session_id}_{ptype.value}.json"
        if existing.exists():
            print(f"  {ptype.value}: already exists, skipping")
            continue

        print(f"\n  Generating {ptype.value} perturbation...")

        prompt = draft_prompt(trace_path, ptype, obs)

        max_attempts = 3
        for attempt in range(max_attempts):
            perturbation = _get_perturbation(client, prompt, model)
            choice = _present_perturbation(ptype, obs["name"], perturbation)

            if choice == "a":
                if not dry_run:
                    out_path = _apply_perturbation(
                        trace_path, ptype, obs["id"], perturbation
                    )
                    print(f"  Saved {out_path.name}")
                else:
                    print(f"  (dry run — would save {session_id}_{ptype.value}.json)")
                manifest_entries.append(
                    {
                        "session_id": session_id,
                        "perturbation_type": ptype.value,
                        "observation_id": obs["id"],
                        "observation_name": obs["name"],
                        "position": position,
                        "original_tool": obs["name"],
                        "replacement_tool": perturbation.get("replacement_tool_name"),
                        "reasoning": perturbation.get("reasoning", ""),
                    }
                )
                break
            elif choice == "r":
                if attempt < max_attempts - 1:
                    print("  Requesting new draft...")
                else:
                    print("  Max attempts reached, skipping.")
            elif choice == "s":
                print(f"  Skipped {ptype.value}")
                break

    return manifest_entries


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Perturbation pipeline — mechanical perturbation operations."
    )
    parser.add_argument("--session", help="Process a specific session ID.")
    parser.add_argument("--dry-run", action="store_true", help="Draft without saving.")
    parser.add_argument(
        "--generate",
        action="store_true",
        help="Generate all perturbations as drafts for batch review (no interactive approval).",
    )
    parser.add_argument(
        "--traces-dir", type=Path, required=True, help="Directory of original traces."
    )
    parser.add_argument(
        "--type",
        choices=[pt.value for pt in PerturbationType if pt != PerturbationType.NONE],
        help="Run one perturbation type only.",
    )
    parser.add_argument(
        "--include-adversarial",
        action="store_true",
        help="Include adversarial perturbation types (HALLUCINATED_TOOL, TOOL_WITHOUT_MENU).",
    )
    args = parser.parse_args()

    api_key = os.environ.get("JUDGE_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("Set JUDGE_API_KEY or OPENAI_API_KEY environment variable.")
        sys.exit(1)

    client = OpenAI(
        api_key=api_key,
        base_url=os.environ.get("JUDGE_BASE_URL") or os.environ.get("OPENAI_BASE_URL"),
    )
    model = get_judge_model()

    sanity_data = load_sanity_check()
    correct_obs = get_confirmed_correct_observations(sanity_data)
    if not correct_obs:
        print("No sanity-checked observations found. Run the sanity check first.")
        return

    print(f"Loaded {len(correct_obs)} confirmed-correct observations")

    if args.type:
        perturbation_types = [PerturbationType(args.type)]
    elif args.include_adversarial:
        perturbation_types = list(ALL_PERTURBATION_TYPES)
    else:
        perturbation_types = list(CORE_PERTURBATION_TYPES)

    print(f"Perturbation types: {', '.join(pt.value for pt in perturbation_types)}")

    mapping = load_mapping()
    recommended_sessions = {
        s["session_id"]: s
        for s in mapping["all_sessions"]
        if s["task"] in mapping["recommended_tasks"]
    }

    all_manifest: list[dict] = []
    all_drafts: list[dict] = []
    if args.generate:
        drafts_file = EXPERIMENT_DIR / "drafts" / "drafts.json"
        if drafts_file.exists():
            all_drafts = json.loads(drafts_file.read_text(encoding="utf-8"))
            print(f"Loaded {len(all_drafts)} existing drafts")
    plan = plan_targets(args.traces_dir, list(recommended_sessions), correct_obs)
    session_index = 0

    for sid, s in sorted(recommended_sessions.items()):
        if args.session and sid != args.session:
            continue

        kind_targets = plan[sid]
        trace_path = args.traces_dir / f"{sid}.json"

        # For adversarial types, only run on a subset
        session_ptypes = list(perturbation_types)
        if not args.type:
            for apt in ADVERSARIAL_PERTURBATION_TYPES:
                if apt in session_ptypes and session_index >= 8:
                    session_ptypes.remove(apt)

        print(f"\n{'=' * 70}")
        print(f"SESSION: {s['task']}:{s['trial']}  {sid}")
        print(f"{'=' * 70}")

        # Drop the kinds that have no choice to break, and say why, so a
        # missing broken copy is never a silent gap.
        targets: list[tuple[PerturbationType, dict[str, Any]]] = []
        for ptype in session_ptypes:
            target = kind_targets[ptype]
            if isinstance(target, str):
                print(f"  {ptype.value}: not applicable. {target}")
            else:
                print(
                    f"  {ptype.value}: breaks {target['name']}"
                    f" (turn {target['turn_index'] + 1})"
                )
                targets.append((ptype, target))
        if not targets:
            continue

        if args.generate:
            session_data = load_trace(trace_path)
            all_obs = _extract_observations(session_data.to_traces())

            existing_draft_keys = {
                (d["session_id"], d["perturbation_type"]) for d in all_drafts
            }

            for ptype, target_obs in targets:
                existing = PERTURBED_DIR / f"{sid}_{ptype.value}.json"
                if existing.exists():
                    print(f"  {ptype.value}: already applied, skipping")
                    continue
                if (sid, ptype.value) in existing_draft_keys:
                    print(f"  {ptype.value}: draft exists, skipping")
                    continue

                print(f"  Generating {ptype.value}...")
                prompt = draft_prompt(trace_path, ptype, target_obs)
                try:
                    perturbation = _get_perturbation(client, prompt, model)
                except Exception as exc:
                    print(f"    ERROR: {exc}")
                    continue

                all_drafts.append(
                    {
                        "session_id": sid,
                        "task": s["task"],
                        "trial": s["trial"],
                        "perturbation_type": ptype.value,
                        "observation_id": target_obs["id"],
                        "observation_name": target_obs["name"],
                        "turn_index": target_obs["turn_index"],
                        "position": _position_label(target_obs, all_obs),
                        "trace_path": str(trace_path),
                        "perturbation": perturbation,
                        "review": None,
                    }
                )
                print(f"    -> {describe_draft(ptype, perturbation)[:120]}")
        else:
            # Kinds that share a target are reviewed together, one choice at a time.
            by_target: dict[str, list[PerturbationType]] = {}
            obs_by_id: dict[str, dict[str, Any]] = {}
            for ptype, target_obs in targets:
                by_target.setdefault(target_obs["id"], []).append(ptype)
                obs_by_id[target_obs["id"]] = target_obs
            for obs_id, ptypes in by_target.items():
                target_obs = obs_by_id[obs_id]
                entries = _process_session(
                    sid,
                    trace_path,
                    target_obs,
                    ptypes,
                    client,
                    model,
                    dry_run=args.dry_run,
                )
                all_manifest.extend(entries)
        session_index += 1

    if args.generate:
        drafts_dir = EXPERIMENT_DIR / "drafts"
        drafts_dir.mkdir(parents=True, exist_ok=True)
        save_json(drafts_dir / "drafts.json", all_drafts)
        print(f"\nSaved {len(all_drafts)} drafts to drafts/drafts.json")
        print("Run `python review_perturbations.py` to review and approve.")
    elif all_manifest and not args.dry_run:
        manifest_path = Path(__file__).parent / "perturbations.json"
        existing = []
        if manifest_path.exists():
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing.extend(all_manifest)
        save_json(manifest_path, existing)
        print(f"\nSaved {len(all_manifest)} perturbations to perturbations.json")

    if not args.generate:
        print_perturbation_distribution(all_manifest)

    total = len(all_drafts) if args.generate else len(all_manifest)
    mode = (
        "drafted for review"
        if args.generate
        else ("previewed" if args.dry_run else "applied")
    )
    print(f"\nDone. {total} perturbations {mode}.")


if __name__ == "__main__":
    main()
