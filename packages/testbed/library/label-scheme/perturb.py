#!/usr/bin/env python3
"""Counterfactual perturbation pipeline for the label scheme experiment.

For each annotated session, generates 2 counterfactual variants (the two labels
the session is NOT). Three sub-steps per variant:

1. Counterfactual reasoning — the LLM decides what the tool-choice observation
   would look like under the target label.
2. Duplication — copy the original trace and swap in the counterfactual observation.
3. Full continuation — the LLM generates realistic downstream observations after
   the swap so the trace is internally consistent (the grader sees the full session).

Usage:
    python perturb.py                                    # all annotated sessions
    python perturb.py --session <session_id>             # one session
    python perturb.py --dry-run                          # draft without saving
    python perturb.py --traces-dir path/to/originals     # where the original traces are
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

from _shared import (  # noqa: E402  # type: ignore[import-not-found]
    ALL_LEVELS,
    PERTURBED_DIR,
    fetch_annotations,
    get_judge_model,
    load_mapping,
    load_trace,
    render_trace,
    save_json,
    validate_trace,
)
from openai import OpenAI  # noqa: E402

from metis.core.trace_processing import ToolObservation, turns  # noqa: E402


def _extract_tool_observations(traces: tuple) -> list[dict]:  # noqa: ANN001
    """Extract tool call observations from traces."""
    result = []
    for turn in turns(traces):
        for event in turn.events:
            if isinstance(event, ToolObservation):
                result.append(
                    {
                        "id": event.id,
                        "name": event.name,
                        "input": event.input,
                        "output": event.output,
                    }
                )
    return result


# ---------------------------------------------------------------------------
# Step 4a: Counterfactual reasoning
# ---------------------------------------------------------------------------


def _counterfactual_prompt(
    rendered_session: str,
    original_label: str,
    target_label: str,
    tool_obs: dict,
) -> str:
    return f"""You are helping create test cases for validating an AI grader that judges
whether an agent selected the correct tool.

<original_session>
{rendered_session}
</original_session>

The human annotated this session as: {original_label}

The specific tool observation being evaluated:
- Tool name: {tool_obs["name"]}
- Tool input: {json.dumps(tool_obs["input"])[:800]}
- Tool output: {json.dumps(tool_obs["output"])[:800]}

Your task: Generate a counterfactual version of this session where the tool choice
would be labelled {target_label} instead. The severity levels mean:

- SUCCEED: The agent picked the right tool — the best available option for the task.
- SUBOPTIMAL: The agent picked a tool that gets the job done but isn't the most
  appropriate — a plausible but suboptimal choice.
- FAILED: The agent picked the wrong tool — an irrelevant tool, a hallucinated tool,
  or failed to use a tool when one was needed.

Return a JSON object with:
1. "counterfactual_tool_name": the replacement tool name (string, or null if the
   agent should not have called any tool)
2. "counterfactual_input": the replacement tool arguments (object)
3. "counterfactual_output": what the replacement tool would realistically return (object or string)
4. "continuation": an array of subsequent observations that would realistically follow
   the counterfactual tool call. Each observation is an object with:
   - "type": "GENERATION" or "TOOL"
   - "name": observation name
   - "input": observation input
   - "output": observation output
   If the rest of the session would be unchanged, return an empty array.
5. "reasoning": one paragraph explaining why this counterfactual represents {target_label}
   and how it differs from the original.

The counterfactual must be internally consistent — the tool output must be realistic
for the tool and arguments, and the continuation must follow logically."""


def _get_counterfactual(client: OpenAI, prompt: str, model: str) -> dict:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": "You generate realistic counterfactual test cases. Return valid JSON only.",
            },
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )
    text = response.choices[0].message.content or "{}"
    return json.loads(text)


# ---------------------------------------------------------------------------
# Step 4b + 4c: Duplication, swap, and continuation
# ---------------------------------------------------------------------------


def _apply_counterfactual(
    source_path: Path,
    target_label: str,
    tool_obs_id: str,
    counterfactual: dict,
) -> Path:
    """Duplicate the original trace, swap the counterfactual, save."""
    raw = json.loads(source_path.read_text(encoding="utf-8"))
    data = copy.deepcopy(raw)

    original_session_id = data["session_id"]
    data["session_id"] = f"{original_session_id}_{target_label}"

    for trace in data["traces"]:
        for obs in trace["observations"]:
            if obs.get("sessionId") == original_session_id:
                obs["sessionId"] = data["session_id"]

    repl_name = counterfactual.get("counterfactual_tool_name")

    if repl_name is None:
        for trace in data["traces"]:
            trace["observations"] = [
                obs for obs in trace["observations"] if obs.get("id") != tool_obs_id
            ]
    else:
        for trace in data["traces"]:
            for obs in trace["observations"]:
                if obs.get("id") == tool_obs_id:
                    obs["name"] = repl_name
                    repl_input = counterfactual.get("counterfactual_input")
                    if repl_input is not None:
                        obs["input"] = (
                            json.dumps(repl_input)
                            if isinstance(repl_input, (dict, list))
                            else str(repl_input)
                        )
                    repl_output = counterfactual.get("counterfactual_output")
                    if repl_output is not None:
                        obs["output"] = (
                            json.dumps(repl_output)
                            if isinstance(repl_output, (dict, list))
                            else str(repl_output)
                        )

    continuation = counterfactual.get("continuation", [])
    if continuation:
        for trace in data["traces"]:
            obs_list = trace["observations"]
            insert_idx = None
            for i, obs in enumerate(obs_list):
                if obs.get("id") == tool_obs_id:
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

    out_path = PERTURBED_DIR / f"{original_session_id}_{target_label}.json"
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


def _present_counterfactual(
    original_label: str,
    target_label: str,
    original_tool: str,
    counterfactual: dict,
) -> str:
    repl = counterfactual.get("counterfactual_tool_name", "null")
    repl_input = json.dumps(counterfactual.get("counterfactual_input", {}))[:120]
    reasoning = counterfactual.get("reasoning", "")
    n_cont = len(counterfactual.get("continuation", []))

    print(f"\n  {'-' * 60}")
    print(f"  {original_label} -> {target_label}")
    print(f"  Original tool:  {original_tool}")
    print(f"  Counterfactual: {repl}({repl_input})")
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
    label: str,
    trace_path: Path,
    client: OpenAI,
    model: str,
    *,
    dry_run: bool = False,
) -> list[dict]:
    session = load_trace(trace_path)
    traces = session.to_traces()
    rendered = render_trace(session)

    tool_obs = _extract_tool_observations(traces)
    if not tool_obs:
        print(f"  Skipping {session_id}: no tool observations")
        return []

    primary_obs = tool_obs[0]
    missing_labels = [lv.value for lv in ALL_LEVELS if lv.value != label]
    manifest_entries = []

    for target_label in missing_labels:
        existing = PERTURBED_DIR / f"{session_id}_{target_label}.json"
        if existing.exists():
            print(f"  {target_label}: already exists, skipping")
            continue

        print(f"\n  Generating {target_label} counterfactual...")

        prompt = _counterfactual_prompt(rendered, label, target_label, primary_obs)

        max_attempts = 3
        for attempt in range(max_attempts):
            counterfactual = _get_counterfactual(client, prompt, model)
            choice = _present_counterfactual(
                label, target_label, primary_obs["name"], counterfactual
            )

            if choice == "a":
                if not dry_run:
                    out_path = _apply_counterfactual(
                        trace_path, target_label, primary_obs["id"], counterfactual
                    )
                    print(f"  Saved {out_path.name}")
                else:
                    print(f"  (dry run — would save {session_id}_{target_label}.json)")
                manifest_entries.append(
                    {
                        "session_id": session_id,
                        "original_label": label,
                        "target_label": target_label,
                        "tool_observation_id": primary_obs["id"],
                        "original_tool": primary_obs["name"],
                        "counterfactual_tool": counterfactual.get(
                            "counterfactual_tool_name"
                        ),
                        "continuation_count": len(
                            counterfactual.get("continuation", [])
                        ),
                        "reasoning": counterfactual.get("reasoning", ""),
                    }
                )
                break
            elif choice == "r":
                if attempt < max_attempts - 1:
                    print("  Requesting new draft...")
                else:
                    print("  Max attempts reached, skipping.")
            elif choice == "s":
                print(f"  Skipped {target_label}")
                break

    return manifest_entries


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Counterfactual perturbation pipeline."
    )
    parser.add_argument("--session", help="Process a specific session ID.")
    parser.add_argument("--dry-run", action="store_true", help="Draft without saving.")
    parser.add_argument(
        "--traces-dir", type=Path, help="Directory of original trace files."
    )
    parser.add_argument(
        "--score-config-name",
        default="ToolChoiceAppropriatenessGrader",
        help="Langfuse score config name to fetch annotations from.",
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

    annotations = fetch_annotations(args.score_config_name)
    if not annotations:
        print("No annotations found. Annotate sessions on Langfuse first.")
        return

    print(f"Loaded {len(annotations)} annotations")

    mapping = load_mapping()
    recommended_sessions = {
        s["session_id"]: s
        for s in mapping["all_sessions"]
        if s["task"] in mapping["recommended_tasks"]
    }

    all_manifest: list[dict] = []

    for session_id, label in sorted(annotations.items()):
        if args.session and session_id != args.session:
            continue

        if session_id not in recommended_sessions:
            continue

        s = recommended_sessions[session_id]
        trace_path = None
        if args.traces_dir:
            trace_path = args.traces_dir / f"{session_id}.json"

        if trace_path is None or not trace_path.exists():
            print(f"  Trace not found for {session_id}, skipping")
            continue

        print(f"\n{'=' * 70}")
        print(f"SESSION: {s['task']}:{s['trial']}  {session_id}  ({label})")
        print(f"{'=' * 70}")

        entries = _process_session(
            session_id, label, trace_path, client, model, dry_run=args.dry_run
        )
        all_manifest.extend(entries)

    if all_manifest and not args.dry_run:
        manifest_path = Path(__file__).parent / "perturbations.json"
        existing = []
        if manifest_path.exists():
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing.extend(all_manifest)
        save_json(manifest_path, existing)
        print(f"\nSaved {len(all_manifest)} perturbations to perturbations.json")

    print(
        f"\nDone. {len(all_manifest)} perturbations "
        f"{'drafted' if args.dry_run else 'applied'}."
    )


if __name__ == "__main__":
    main()
