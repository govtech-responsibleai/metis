#!/usr/bin/env python3
"""Set up a Langfuse annotation queue for the label scheme experiment.

Parses grader-validation/northstar-evals-grader-mapping.html to find traces
assigned to the target grader, creates an annotation queue in Langfuse, and
adds those traces to it.

Usage:
    python annotate_setup.py                                       # default grader
    python annotate_setup.py --grader ToolChoiceAppropriatenessGrader
    python annotate_setup.py --queue-name "tool-choice-validation"
    python annotate_setup.py --dry-run                             # list traces only
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import get_langfuse_client  # noqa: E402  # type: ignore[import-not-found]

MAPPING_HTML = (
    Path(__file__).resolve().parents[4]
    / "grader-validation"
    / "northstar-evals-grader-mapping.html"
)

DEFAULT_GRADER = "ToolChoiceAppropriatenessGrader"


def parse_grader_sessions(html_path: Path, grader_name: str) -> list[str]:
    """Extract session IDs linked to a grader from the mapping HTML."""
    text = html_path.read_text(encoding="utf-8")

    grader_idx = text.find(f"<code>{grader_name}</code>")
    if grader_idx < 0:
        grader_idx = text.find(grader_name)
    if grader_idx < 0:
        return []

    row_start = text.rfind("<tr", 0, grader_idx)
    row_end = text.find("</tr>", grader_idx)
    if row_start < 0 or row_end < 0:
        return []

    row_html = text[row_start : row_end + 5]
    session_ids = re.findall(r"sessions/([a-f0-9-]{36})", row_html)
    return list(dict.fromkeys(session_ids))


def setup_annotation_queue(
    grader_name: str,
    queue_name: str | None = None,
    *,
    dry_run: bool = False,
) -> None:
    if not MAPPING_HTML.exists():
        print(f"Mapping file not found: {MAPPING_HTML}")
        sys.exit(1)

    session_ids = parse_grader_sessions(MAPPING_HTML, grader_name)
    if not session_ids:
        print(f"No sessions found for {grader_name} in {MAPPING_HTML}")
        sys.exit(1)

    queue_name = queue_name or f"{grader_name.lower()}-validation"

    print(f"Grader: {grader_name}")
    print(f"Sessions found: {len(session_ids)}")
    print(f"Queue name: {queue_name}")

    if dry_run:
        print("\nSession IDs:")
        for sid in session_ids:
            print(f"  {sid}")
        print("\n(dry run -- no queue created)")
        return

    langfuse = get_langfuse_client()

    print(f"\nCreating annotation queue '{queue_name}'...")
    try:
        queue = langfuse.api.annotation_queues.create(
            name=queue_name,
            description=f"Label scheme experiment — human annotations for {grader_name}",
            score_configs=[
                {
                    "name": "behavior_levels",
                    "data_type": "CATEGORICAL",
                    "categories": [
                        {"label": "SUCCEED", "value": 2},
                        {"label": "SUBOPTIMAL", "value": 1},
                        {"label": "FAIL", "value": 0},
                    ],
                }
            ],
        )
        queue_id = queue.id
        print(f"  Created queue: {queue_id}")
    except Exception as exc:
        print(f"  Failed to create queue: {exc}")
        print("  The queue may already exist — check Langfuse.")
        return

    print(f"\nAdding {len(session_ids)} traces to the queue...")
    added = 0
    for sid in session_ids:
        try:
            langfuse.api.annotation_queues.add_item(
                queue_id=queue_id,
                source_type="TRACE",
                source_id=sid,
            )
            added += 1
        except Exception as exc:
            print(f"  Failed to add {sid}: {exc}")

    print(f"\nDone. Added {added}/{len(session_ids)} traces to queue '{queue_name}'.")
    print(
        "Annotators can now label each trace as SUCCEED, SUBOPTIMAL, or FAIL in Langfuse."
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Set up a Langfuse annotation queue from the grader mapping."
    )
    parser.add_argument(
        "--grader",
        default=DEFAULT_GRADER,
        help=f"Grader name (default: {DEFAULT_GRADER}).",
    )
    parser.add_argument("--queue-name", help="Custom queue name.")
    parser.add_argument("--dry-run", action="store_true", help="List traces only.")
    args = parser.parse_args()

    setup_annotation_queue(args.grader, args.queue_name, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
