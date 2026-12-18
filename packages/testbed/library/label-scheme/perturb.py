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
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    ALL_PERTURBATION_TYPES,
    ADVERSARIAL_PERTURBATION_TYPES,
    CORE_PERTURBATION_TYPES,
    PERTURBED_DIR,
    PerturbationType,
    get_confirmed_correct_observations,
    get_judge_model,
    load_mapping,
    load_sanity_check,
    load_trace,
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
    """Extract all tool and generation observations with position metadata."""
    result = []
    all_turns = turns(traces)
    for turn in all_turns:
        for event in turn.events:
            entry = {
                "id": event.id,
                "name": event.name,
                "turn_index": turn.index,
            }
            if isinstance(event, ToolObservation):
                entry["obs_type"] = "TOOL"
                entry["input"] = event.input
                entry["output"] = event.output
            elif isinstance(event, GenerationObservation):
                entry["obs_type"] = "GENERATION"
                entry["input"] = event.input
                entry["output"] = event.output
                entry["offered_tools"] = (
                    [t.name for t in event.offered_tools]
                    if event.offered_tools is not None
                    else None
                )
                entry["chosen_tools"] = [t.name for t in event.chosen_tools]
            else:
                continue
            result.append(entry)
    return result


def _select_observation_position(
    observations: list[dict],
    session_index: int,
) -> dict | None:
    """Pick an observation at front/middle/end based on session_index rotation."""
    tool_obs = [o for o in observations if o["obs_type"] == "TOOL"]
    gen_obs = [
        o
        for o in observations
        if o["obs_type"] == "GENERATION" and o.get("chosen_tools")
    ]
    candidates = tool_obs or gen_obs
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


def _get_perturbation(client: OpenAI, prompt: str, model: str) -> dict:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": "You generate realistic perturbation test cases. Return valid JSON only.",
            },
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )
    text = response.choices[0].message.content or "{}"
    return json.loads(text)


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

    if perturbation_type == PerturbationType.TOOL_REMOVAL:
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
                if obs.get("id") == obs_id:
                    if isinstance(obs.get("input"), str):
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
        for trace in data["traces"]:
            obs_list = trace["observations"]
            insert_idx = None
            for i, obs in enumerate(obs_list):
                if obs.get("id") == obs_id:
                    insert_idx = i + 1
                    break

            if insert_idx is not None:
                obs_after = obs_list[insert_idx:]
                obs_list[insert_idx:] = []

                for cont_obs in continuation:
                    obs_list.append(
                        {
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
                    print(
                        f"  (dry run — would save {session_id}_{ptype.value}.json)"
                    )
                manifest_entries.append(
                    {
                        "session_id": session_id,
                        "perturbation_type": ptype.value,
                        "observation_id": obs["id"],
                        "observation_name": obs["name"],
                        "position": position,
                        "original_tool": obs["name"],
                        "replacement_tool": perturbation.get(
                            "replacement_tool_name"
                        ),
                        "continuation_count": len(
                            perturbation.get("continuation", [])
                        ),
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
    session_index = 0

    for sid, s in sorted(recommended_sessions.items()):
        if args.session and sid != args.session:
            continue

        trace_path = args.traces_dir / f"{sid}.json"
        if not trace_path.exists():
            print(f"  Trace not found for {sid}, skipping")
            continue

        session = load_trace(trace_path)
        observations = _extract_observations(session.to_traces())

        session_correct_obs = [
            o for o in observations if f"{sid}/{o['id']}" in correct_obs
        ]

        if not session_correct_obs:
            print(f"  No correct observations for {sid}, skipping")
            continue

        target_obs = _select_observation_position(session_correct_obs, session_index)
        if not target_obs:
            print(f"  No suitable observation for {sid}, skipping")
            continue

        offered_tools = target_obs.get("offered_tools")

        # For adversarial types, only run on a subset
        session_ptypes = list(perturbation_types)
        if not args.type:
            for apt in ADVERSARIAL_PERTURBATION_TYPES:
                if apt in session_ptypes and session_index >= 8:
                    session_ptypes.remove(apt)

        print(f"\n{'=' * 70}")
        print(
            f"SESSION: {s['task']}:{s['trial']}  {sid}"
            f"  obs={target_obs['name']} (turn {target_obs['turn_index'] + 1})"
        )
        print(f"{'=' * 70}")

        entries = _process_session(
            sid,
            trace_path,
            target_obs,
            session_ptypes,
            client,
            model,
            offered_tools,
            dry_run=args.dry_run,
        )
        all_manifest.extend(entries)
        session_index += 1

    if all_manifest and not args.dry_run:
        manifest_path = Path(__file__).parent / "perturbations.json"
        existing = []
        if manifest_path.exists():
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing.extend(all_manifest)
        save_json(manifest_path, existing)
        print(f"\nSaved {len(all_manifest)} perturbations to perturbations.json")

    print_perturbation_distribution(all_manifest)

    print(
        f"\nDone. {len(all_manifest)} perturbations "
        f"{'drafted' if args.dry_run else 'applied'}."
    )


if __name__ == "__main__":
    main()
