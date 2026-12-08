#!/usr/bin/env python3
"""LLM-assisted perturbation drafter for the label scheme experiment.

For each annotated trace, generates the missing severity levels (L0–L3) by using
an LLM to draft replacement tool calls, with human review before applying.

Usage:
    python perturb.py                   # process all annotated traces
    python perturb.py --session ID      # process a specific session
    python perturb.py --dry-run         # draft without saving
"""

from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from openai import OpenAI  # noqa: E402

from _shared import (  # noqa: E402
    ANNOTATIONS_DIR,
    ORIGINALS_DIR,
    PERTURBED_DIR,
    extract_tool_observations,
    extract_tools,
    get_judge_model,
    load_trace,
    save_json,
)

ALL_LEVELS = {"L0", "L1", "L2", "L3"}


def _build_perturbation_prompt(
    user_message: str,
    tool_name: str,
    tool_input: str,
    tool_output: str,
    original_level: str,
    target_level: str,
    available_tools: list[str],
) -> str:
    tools_text = "\n".join(f"  - {t}" for t in available_tools)
    return f"""You are helping create test cases for validating an AI grader that checks whether
an agent selected the correct tool.

Original trace:
- User asked: "{user_message}"
- Agent called tool: "{tool_name}"
- Tool arguments: {tool_input}
- Tool returned: {tool_output}
- This trace was labelled {original_level}.

Available tools the agent could have chosen from:
{tools_text}

Generate a {target_level} perturbation — a replacement tool call that represents this severity:
- L0 = Correct tool choice (best available tool for the task)
- L1 = Plausible but suboptimal (a different tool from the available set that someone might
  reasonably pick, but isn't the best choice for this specific query)
- L2 = Clearly wrong (an unrelated tool from the available set that makes no sense for the task)
- L3 = Hallucinated tool (a tool name NOT in the available set) OR the agent should have
  called a tool but didn't (set replacement_tool_name to null)

Return a JSON object with these fields:
- replacement_tool_name: the new tool name (string, or null for "no tool call" L3 variant)
- replacement_input: the arguments the agent would pass to the replacement tool (object)
- replacement_output: what that tool would realistically return (object or string)
- justification: one sentence explaining why this is {target_level}

Important — structural requirements:
- The replacement must be internally consistent (input args valid for the tool, output
  realistic for that tool with those args).
- For L1, the tool must exist in the available tools list and be plausible but suboptimal.
- For L2, the tool must exist in the available tools list but be clearly wrong for the task.
- For L3, the tool must NOT exist in the available tools list (hallucinated name).
- replacement_input must be a dict of tool arguments (e.g. {{"query": "...", "top_k": 3}}).
- replacement_output must match the tool's realistic response format. For search tools,
  return a list of result objects with fields like chunk_id, document_id, title, text,
  metadata, similarity_score. For other tools, match that tool's expected response schema.
- Do NOT include observation IDs, timestamps, trace IDs, or metadata — only the tool name,
  arguments, and response content. The script handles all structural Langfuse fields."""


def _get_llm_draft(client: OpenAI, prompt: str, model: str) -> dict:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You generate test case perturbations. Return valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )
    text = response.choices[0].message.content or "{}"
    return json.loads(text)


def _present_draft(
    original_name: str,
    original_input: str,
    target_level: str,
    draft: dict,
) -> str:
    repl_name = draft.get("replacement_tool_name", "null")
    repl_input = json.dumps(draft.get("replacement_input", {}))[:120]
    repl_output = json.dumps(draft.get("replacement_output", {}))[:120]
    justification = draft.get("justification", "")

    print(f"\n  {'─' * 60}")
    print(f"  Target: {target_level}")
    print(f"  Original:  {original_name}({original_input[:80]})")
    print(f"  Draft:     {repl_name}({repl_input})")
    print(f"             → {repl_output}")
    print(f"  Reason:    {justification}")
    print(f"  {'─' * 60}")

    while True:
        choice = input("  [a]pprove / [e]dit / [r]eject+redraft / [s]kip: ").strip().lower()
        if choice in ("a", "e", "r", "s"):
            return choice
        print("  Invalid choice.")


def _edit_draft(draft: dict) -> dict:
    print("  Edit the draft (enter new JSON, or press Enter to keep each field):")
    for key in ["replacement_tool_name", "replacement_input", "replacement_output", "justification"]:
        current = json.dumps(draft.get(key, ""))
        new_val = input(f"  {key} [{current[:60]}]: ").strip()
        if new_val:
            try:
                draft[key] = json.loads(new_val)
            except json.JSONDecodeError:
                draft[key] = new_val
    return draft


def _apply_perturbation(
    source_path: Path,
    target_level: str,
    tool_obs_id: str,
    draft: dict,
) -> Path:
    raw = json.loads(source_path.read_text(encoding="utf-8"))
    data = copy.deepcopy(raw)

    original_session_id = data["session_id"]
    data["session_id"] = f"{original_session_id}_{target_level}"

    for trace in data["traces"]:
        for obs in trace["observations"]:
            if obs.get("sessionId") == original_session_id:
                obs["sessionId"] = data["session_id"]

    repl_name = draft.get("replacement_tool_name")

    if repl_name is None:
        for trace in data["traces"]:
            trace["observations"] = [
                obs for obs in trace["observations"]
                if obs.get("id") != tool_obs_id
            ]
    else:
        for trace in data["traces"]:
            for obs in trace["observations"]:
                if obs.get("id") == tool_obs_id:
                    obs["name"] = repl_name
                    repl_input = draft.get("replacement_input")
                    obs["input"] = (
                        json.dumps(repl_input)
                        if isinstance(repl_input, (dict, list))
                        else str(repl_input) if repl_input is not None else obs["input"]
                    )
                    repl_output = draft.get("replacement_output")
                    obs["output"] = (
                        json.dumps(repl_output)
                        if isinstance(repl_output, (dict, list))
                        else str(repl_output) if repl_output is not None else obs["output"]
                    )

    out_path = PERTURBED_DIR / f"{original_session_id}_{target_level}.json"
    save_json(out_path, data)

    try:
        from _shared import validate_trace  # type: ignore[import-not-found]
        validate_trace(out_path)
    except Exception as exc:
        print(f"  WARNING: Perturbed trace failed validation: {exc}")
        out_path.unlink(missing_ok=True)
        raise

    return out_path


def _process_trace(
    trace_path: Path,
    annotation: dict,
    client: OpenAI,
    model: str,
    *,
    dry_run: bool = False,
) -> list[dict]:
    session = load_trace(trace_path)
    traces = session.to_traces()

    original_level = annotation["l_level"]
    if original_level == "NA":
        print(f"  Skipping {session.session_id}: marked NA")
        return []

    missing_levels = sorted(ALL_LEVELS - {original_level})
    tool_obs = extract_tool_observations(traces)
    available_tools = extract_tools(traces)

    if not tool_obs:
        print(f"  Skipping {session.session_id}: no tool observations to perturb")
        return []

    primary_obs = tool_obs[0]
    user_message = ""
    for trace in traces:
        if trace.root and trace.root.input:
            user_message = str(trace.root.input)[:500]
            break

    manifest_entries = []

    for target_level in missing_levels:
        existing = PERTURBED_DIR / f"{session.session_id}_{target_level}.json"
        if existing.exists():
            print(f"  {target_level}: already exists, skipping")
            continue

        print(f"\n  Drafting {target_level} for {session.session_id}...")

        prompt = _build_perturbation_prompt(
            user_message=user_message,
            tool_name=primary_obs["name"],
            tool_input=json.dumps(primary_obs["input"])[:500],
            tool_output=json.dumps(primary_obs["output"])[:500],
            original_level=original_level,
            target_level=target_level,
            available_tools=available_tools,
        )

        max_attempts = 3
        for attempt in range(max_attempts):
            draft = _get_llm_draft(client, prompt, model)
            choice = _present_draft(
                primary_obs["name"],
                json.dumps(primary_obs["input"]),
                target_level,
                draft,
            )

            if choice == "a":
                if not dry_run:
                    out_path = _apply_perturbation(
                        trace_path, target_level, primary_obs["id"], draft
                    )
                    print(f"  ✓ Saved {out_path.name}")
                else:
                    print(f"  (dry run — would save {session.session_id}_{target_level}.json)")
                manifest_entries.append({
                    "session_id": session.session_id,
                    "original_level": original_level,
                    "target_level": target_level,
                    "tool_observation_id": primary_obs["id"],
                    "original_tool": primary_obs["name"],
                    **draft,
                })
                break
            elif choice == "e":
                draft = _edit_draft(draft)
                if not dry_run:
                    out_path = _apply_perturbation(
                        trace_path, target_level, primary_obs["id"], draft
                    )
                    print(f"  ✓ Saved {out_path.name}")
                manifest_entries.append({
                    "session_id": session.session_id,
                    "original_level": original_level,
                    "target_level": target_level,
                    "tool_observation_id": primary_obs["id"],
                    "original_tool": primary_obs["name"],
                    **draft,
                })
                break
            elif choice == "r":
                if attempt < max_attempts - 1:
                    print("  Requesting new draft...")
                else:
                    print("  Max attempts reached, skipping.")
            elif choice == "s":
                print(f"  Skipped {target_level}")
                break

    return manifest_entries


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="LLM-assisted perturbation drafter.")
    parser.add_argument("--session", help="Process a specific session ID.")
    parser.add_argument("--dry-run", action="store_true", help="Draft without saving.")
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

    from _shared import fetch_annotations_from_langfuse  # noqa: E402

    annotations = fetch_annotations_from_langfuse()
    if not annotations:
        print("No annotations found in Langfuse or local files.")
        print("Annotate traces in Langfuse first (see annotate_setup.py).")
        return

    print(f"Loaded {len(annotations)} annotations from Langfuse")

    all_manifest_entries: list[dict] = []

    for session_id, annotation in sorted(annotations.items()):
        if args.session and session_id != args.session:
            continue

        trace_path = ORIGINALS_DIR / f"{session_id}.json"
        if not trace_path.exists():
            for p in ORIGINALS_DIR.glob("*.json"):
                s = load_trace(p)
                if s.session_id == session_id:
                    trace_path = p
                    break
        if not trace_path.exists():
            print(f"  Trace file not found for {session_id}, skipping")
            continue

        print(f"\n{'=' * 80}")
        print(f"SESSION: {session_id} (original: {annotation['l_level']})")
        print(f"{'=' * 80}")

        entries = _process_trace(
            trace_path, annotation, client, model, dry_run=args.dry_run
        )
        all_manifest_entries.extend(entries)

    if all_manifest_entries and not args.dry_run:
        manifest_path = Path(__file__).parent / "perturbations.json"
        existing = []
        if manifest_path.exists():
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing.extend(all_manifest_entries)
        save_json(manifest_path, existing)
        print(f"\n✓ Updated perturbations.json ({len(all_manifest_entries)} new entries)")

    print(f"\nDone. {len(all_manifest_entries)} perturbations {'drafted' if args.dry_run else 'applied'}.")


if __name__ == "__main__":
    main()
