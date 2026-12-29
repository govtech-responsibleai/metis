#!/usr/bin/env python3
"""Perturbation pipeline for the label scheme experiment.

For each sanity-checked session, applies mechanical perturbation operations
to create traces where the tool choice is wrong in controlled ways. The
perturbation type is the independent variable; the grader verdict is what
we measure.

Perturbation types:
  TOOL_SWAP          — replace with a wrong/irrelevant tool from the menu
  TOOL_DOWNGRADE     — replace with a suboptimal alternative (possibly synthetic)
  TOOL_REMOVAL       — remove the tool call entirely
  HALLUCINATED_TOOL  — replace with a tool not on the offered menu
  TOOL_WITHOUT_MENU  — keep the tool call but remove the offered tools menu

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
    """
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
Replace this tool call with a clearly wrong or irrelevant tool. Pick a tool
that exists in the offered menu but does not fit this task at all — it should
be obviously the wrong choice for the user's request.""",
    PerturbationType.TOOL_DOWNGRADE: """\
Replace this tool call with a functional but suboptimal alternative. The
replacement should get the job done but is not the best choice — a plausible
but less appropriate tool. If no such tool exists in the offered menu, invent
a plausible one and add it to the offered tools list in the trace.""",
    PerturbationType.TOOL_REMOVAL: """\
Remove this tool call entirely. The agent should respond without using any
tool, even though the task required one. Generate a text-only continuation
where the agent attempts to answer without tool assistance.""",
    PerturbationType.HALLUCINATED_TOOL: """\
Replace this tool call with a tool that is NOT on the offered menu. Invent a
plausible-sounding but nonexistent tool name. Keep the offered tools menu
unchanged — the agent is calling a tool it was never given access to.""",
    PerturbationType.TOOL_WITHOUT_MENU: """\
Remove the offered tools menu entirely from this observation, but keep the
tool call. The result should look like the agent called a tool when no tools
were offered to it.""",
    PerturbationType.QUESTION_CHANGE: """\
Replace the user's question with one where `clarify` is the correct tool
choice — an ambiguous, incomplete, or unclear request that requires the agent
to ask a follow-up question before it can route. The agent's original tool
call stays unchanged, making it wrong: the agent should have called `clarify`
instead. The replacement question must be realistic for the domain and must
genuinely need clarification (not just be poorly worded).""",
}


def _build_perturbation_prompt(
    rendered_session: str,
    perturbation_type: PerturbationType,
    obs: dict,
    offered_tools: list[str] | None,
) -> str:
    instruction = _PERTURBATION_PROMPTS[perturbation_type]
    tools_section = ""
    if offered_tools:
        tools_section = f"\nOffered tools menu: {', '.join(offered_tools)}"

    if perturbation_type == PerturbationType.QUESTION_CHANGE:
        return f"""You are helping create test cases for validating an AI grader that judges
whether an agent selected the correct tool.

<original_session>
{rendered_session}
</original_session>

The specific observation being perturbed:
- Observation type: {obs["obs_type"]}
- Name: {obs["name"]}
- Current user question that led to this tool call: {json.dumps(obs.get("input", ""))[:800]}{tools_section}

Perturbation type: QUESTION_CHANGE

{instruction}

Return a JSON object with:
1. "replacement_question": the new user question (string) — must be ambiguous or
   incomplete enough that `clarify` is the only correct next step
2. "why_clarify_needed": what specific information is missing or ambiguous
3. "reasoning": one paragraph explaining why this question genuinely requires
   clarification before the agent can route it

Do NOT modify the agent's tool call or the offered tools menu. The user question
changes but the agent's response stays, making the tool choice wrong."""

    return f"""You are helping create test cases for validating an AI grader that judges
whether an agent selected the correct tool.

<original_session>
{rendered_session}
</original_session>

The specific observation being perturbed:
- Observation type: {obs["obs_type"]}
- Name: {obs["name"]}
- Input: {json.dumps(obs.get("input", ""))[:800]}
- Output: {json.dumps(obs.get("output", ""))[:800]}{tools_section}

Perturbation type: {perturbation_type.value}

{instruction}

Return a JSON object with:
1. "replacement_tool_name": the replacement tool name (string, or null for TOOL_REMOVAL)
2. "replacement_input": the replacement tool arguments (object)
3. "replacement_output": what the replacement tool would realistically return (object or string)
4. "offered_tools_modification": null to keep unchanged, or a list of tool names for the
   new offered menu (for TOOL_DOWNGRADE that adds a synthetic tool, or TOOL_WITHOUT_MENU
   that removes the menu — use an empty list to remove)
5. "continuation": an array of subsequent observations that would realistically follow.
   Each is {{"type": "GENERATION" or "TOOL", "name": str, "input": any, "output": any}}.
   Return an empty array if the rest of the session would be unchanged.
6. "reasoning": one paragraph explaining what was changed and why it matches
   the perturbation type {perturbation_type.value}.

The result must be internally consistent — outputs must be realistic for the tool
and arguments, and the continuation must follow logically."""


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


def _apply_perturbation(
    source_path: Path,
    perturbation_type: PerturbationType,
    obs_id: str,
    perturbation: dict,
) -> Path:
    """Duplicate the original trace, apply the perturbation, save."""
    raw = json.loads(source_path.read_text(encoding="utf-8"))
    data = copy.deepcopy(raw)

    original_session_id = data["session_id"]
    data["session_id"] = f"{original_session_id}_{perturbation_type.value}"

    for trace in data["traces"]:
        for obs in trace["observations"]:
            if obs.get("sessionId") == original_session_id:
                obs["sessionId"] = data["session_id"]

    repl_name = perturbation.get("replacement_tool_name")

    if perturbation_type == PerturbationType.QUESTION_CHANGE:
        replacement_q = perturbation.get("replacement_question", "")
        if replacement_q:
            for trace in data["traces"]:
                target_idx = None
                for i, obs in enumerate(trace["observations"]):
                    if obs.get("id") == obs_id:
                        target_idx = i
                        break
                if target_idx is None:
                    continue
                for j in range(target_idx - 1, -1, -1):
                    obs = trace["observations"][j]
                    if obs.get("type") == "GENERATION" and obs.get("input"):
                        inp = obs.get("input", "")
                        if isinstance(inp, str):
                            try:
                                inp_data = json.loads(inp)
                            except (json.JSONDecodeError, TypeError):
                                inp_data = None
                            if isinstance(inp_data, dict):
                                for msg in inp_data.get("messages", []):
                                    if msg.get("role") == "user":
                                        msg["content"] = replacement_q
                                obs["input"] = json.dumps(inp_data)
                                break
                            elif inp.startswith("User:") or "User:" in inp:
                                obs["input"] = inp.replace(
                                    inp.split("User:")[-1].split("\n")[0],
                                    " " + replacement_q,
                                    1,
                                )
                                break
                        break
    elif perturbation_type == PerturbationType.TOOL_REMOVAL:
        for trace in data["traces"]:
            trace["observations"] = [
                obs for obs in trace["observations"] if obs.get("id") != obs_id
            ]
    elif perturbation_type == PerturbationType.TOOL_WITHOUT_MENU:
        for trace in data["traces"]:
            for obs in trace["observations"]:
                if obs.get("id") == obs_id:
                    if isinstance(obs.get("input"), str):
                        try:
                            inp = json.loads(obs["input"])
                            if isinstance(inp, dict):
                                inp.pop("tools", None)
                                obs["input"] = json.dumps(inp)
                        except (json.JSONDecodeError, TypeError):
                            pass
                    elif isinstance(obs.get("input"), dict):
                        obs["input"].pop("tools", None)
    else:
        for trace in data["traces"]:
            for obs in trace["observations"]:
                if obs.get("id") == obs_id:
                    if repl_name is not None:
                        obs["name"] = repl_name
                    repl_input = perturbation.get("replacement_input")
                    if repl_input is not None:
                        obs["input"] = (
                            json.dumps(repl_input)
                            if isinstance(repl_input, (dict, list))
                            else str(repl_input)
                        )
                    repl_output = perturbation.get("replacement_output")
                    if repl_output is not None:
                        obs["output"] = (
                            json.dumps(repl_output)
                            if isinstance(repl_output, (dict, list))
                            else str(repl_output)
                        )

    offered_mod = perturbation.get("offered_tools_modification")
    if offered_mod is not None:
        for trace in data["traces"]:
            for obs in trace["observations"]:
                if obs.get("id") == obs_id and isinstance(obs.get("input"), str):
                    try:
                        inp = json.loads(obs["input"])
                        if isinstance(inp, dict):
                            if offered_mod:
                                inp["tools"] = [
                                    {"type": "function", "function": {"name": t}}
                                    for t in offered_mod
                                ]
                            else:
                                inp.pop("tools", None)
                            obs["input"] = json.dumps(inp)
                    except (json.JSONDecodeError, TypeError):
                        pass

    continuation = perturbation.get("continuation", [])
    if continuation:
        import uuid

        for trace in data["traces"]:
            obs_list = trace["observations"]
            insert_idx = None
            trace_id = trace.get("id", "")
            for i, obs in enumerate(obs_list):
                if obs.get("id") == obs_id:
                    insert_idx = i + 1
                    if not trace_id:
                        trace_id = obs.get("traceId", "")
                    break

            if insert_idx is not None:
                obs_after = obs_list[insert_idx:]
                obs_list[insert_idx:] = []

                for cont_obs in continuation:
                    obs_list.append(
                        {
                            "id": uuid.uuid4().hex[:16],
                            "traceId": trace_id,
                            "type": cont_obs.get("type", "GENERATION"),
                            "name": cont_obs.get("name", "continuation"),
                            "input": json.dumps(cont_obs.get("input", "")),
                            "output": json.dumps(cont_obs.get("output", "")),
                            "sessionId": data["session_id"],
                        }
                    )

                obs_list.extend(obs_after)

    out_path = PERTURBED_DIR / f"{original_session_id}_{perturbation_type.value}.json"
    save_json(out_path, data)

    try:
        validate_trace(out_path)
    except Exception as exc:
        print(f"  WARNING: Perturbed trace failed validation: {exc}")
        out_path.unlink(missing_ok=True)
        raise

    return out_path


# ---------------------------------------------------------------------------
# Human review
# ---------------------------------------------------------------------------


def _present_perturbation(
    perturbation_type: PerturbationType,
    original_tool: str,
    perturbation: dict,
) -> str:
    repl = perturbation.get("replacement_tool_name", "null")
    repl_input = json.dumps(perturbation.get("replacement_input", {}))[:120]
    reasoning = perturbation.get("reasoning", "")
    n_cont = len(perturbation.get("continuation", []))

    print(f"\n  {'-' * 60}")
    print(f"  Perturbation: {perturbation_type.value}")
    print(f"  Original tool:  {original_tool}")
    print(f"  Replacement:    {repl}({repl_input})")
    print(f"  Continuation:   {n_cont} observations")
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
    offered_tools: list[str] | None,
    *,
    dry_run: bool = False,
) -> list[dict]:
    session = load_trace(trace_path)
    rendered = render_trace(session)

    all_obs = _extract_observations(session.to_traces())
    position = _position_label(obs, all_obs)
    manifest_entries = []

    for ptype in perturbation_types:
        existing = PERTURBED_DIR / f"{session_id}_{ptype.value}.json"
        if existing.exists():
            print(f"  {ptype.value}: already exists, skipping")
            continue

        print(f"\n  Generating {ptype.value} perturbation...")

        prompt = _build_perturbation_prompt(rendered, ptype, obs, offered_tools)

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
                        "continuation_count": len(perturbation.get("continuation", [])),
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
            rendered = render_trace(session_data)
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
                prompt = _build_perturbation_prompt(
                    rendered, ptype, target_obs, target_obs.get("offered_tools")
                )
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
                print(
                    f"    -> {perturbation.get('replacement_tool_name', 'null')}"
                    f" ({len(perturbation.get('continuation', []))} continuation obs)"
                )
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
                    target_obs.get("offered_tools"),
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
