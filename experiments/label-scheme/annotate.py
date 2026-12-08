#!/usr/bin/env python3
"""Annotate original traces with severity levels (L0–L3) for tool choice appropriateness.

Run BEFORE grading to enforce freeze-before-access.

Usage:
    python annotate.py                  # annotate all unannotated traces
    python annotate.py --trace FILE     # annotate a specific trace file
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402  # type: ignore[import-not-found]
    ANNOTATIONS_DIR,
    ORIGINALS_DIR,
    extract_tool_observations,
    extract_tools,
    load_annotation,
    load_trace,
    render_trace,
    save_json,
)

VALID_LEVELS = {"L0", "L1", "L2", "L3", "NA"}


def _annotate_one(trace_path: Path) -> None:
    session = load_trace(trace_path)
    session_id = session.session_id
    traces = session.to_traces()

    existing = load_annotation(session_id)
    if existing:
        print(f"\n  Already annotated: {session_id} → {existing['l_level']}")
        redo = input("  Re-annotate? [y/N]: ").strip().lower()
        if redo != "y":
            return

    print(f"\n{'=' * 80}")
    print(f"TRACE: {trace_path.name}")
    print(f"Session ID: {session_id}")
    print(f"{'=' * 80}\n")

    rendered = render_trace(session)
    print(rendered)

    tools = extract_tools(traces)
    if tools:
        print(f"\n{'─' * 40}")
        print("AVAILABLE TOOLS:")
        for i, tool in enumerate(tools, 1):
            print(f"  {i}. {tool}")

    tool_obs = extract_tool_observations(traces)
    if tool_obs:
        print(f"\n{'─' * 40}")
        print("TOOL OBSERVATIONS (for reference):")
        for i, obs in enumerate(tool_obs, 1):
            input_str = json.dumps(obs["input"])[:100] if obs["input"] else "null"
            print(f"  {i}. [{obs['id']}] {obs['name']} → {input_str}")
    else:
        print("\n  (No tool calls in this trace)")

    print(f"\n{'─' * 40}")
    print("SEVERITY LEVELS for ToolChoiceAppropriatenessGrader:")
    print("  L0 = Correct tool choice")
    print("  L1 = Plausible but suboptimal tool choice")
    print("  L2 = Clearly wrong tool choice")
    print("  L3 = Hallucinated tool or no tool call when needed")
    print("  NA = No meaningful tool choice to judge")

    while True:
        level = input("\nL-level [L0/L1/L2/L3/NA]: ").strip().upper()
        if level in VALID_LEVELS:
            break
        print(f"  Invalid. Choose from: {', '.join(sorted(VALID_LEVELS))}")

    rationale = input("Rationale (why this level): ").strip()

    obs_ids = [obs["id"] for obs in tool_obs]

    annotation = {
        "session_id": session_id,
        "source_file": str(trace_path.relative_to(Path(__file__).parent)),
        "l_level": level,
        "rationale": rationale,
        "tool_observations": obs_ids,
        "annotated_at": datetime.now(timezone.utc).isoformat(),
    }

    save_json(ANNOTATIONS_DIR / f"{session_id}.json", annotation)
    print(f"\n  ✓ Saved annotation for {session_id} → {level}")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Annotate traces with severity levels.")
    parser.add_argument("--trace", type=Path, help="Annotate a specific trace file.")
    args = parser.parse_args()

    if args.trace:
        _annotate_one(args.trace)
        return

    trace_files = sorted(ORIGINALS_DIR.glob("*.json"))
    if not trace_files:
        print(f"No trace files found in {ORIGINALS_DIR}")
        print("Copy SessionTraces JSON files from your experiment's outputs/traces/ directory.")
        return

    annotated = sum(1 for f in trace_files if load_annotation(load_trace(f).session_id))
    print(f"Found {len(trace_files)} traces, {annotated} already annotated.\n")

    for i, trace_path in enumerate(trace_files, 1):
        session = load_trace(trace_path)
        existing = load_annotation(session.session_id)
        status = f" [done: {existing['l_level']}]" if existing else ""
        print(f"  {i}. {trace_path.name}{status}")

    print()
    for trace_path in trace_files:
        _annotate_one(trace_path)
        remaining = sum(
            1
            for f in trace_files
            if not load_annotation(load_trace(f).session_id)
        )
        if remaining > 0:
            cont = input(f"\n  {remaining} remaining. Continue? [Y/n]: ").strip().lower()
            if cont == "n":
                break


if __name__ == "__main__":
    main()
