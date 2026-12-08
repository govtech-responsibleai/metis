#!/usr/bin/env python3
"""Set up Langfuse annotation queue for the label scheme experiment.

Creates the annotation queue and adds all trace sessions programmatically.

Usage:
    python annotate_setup.py              # create queue + add traces
    python annotate_setup.py --verify     # verify annotations exist after labelling
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    ORIGINALS_DIR,
    SEVERITY_SCORE_NAME,
    _get_langfuse_api_client,
    fetch_annotations_from_langfuse,
    load_trace,
)

QUEUE_NAME = "Label Scheme Experiment"


def _map_traces() -> list[dict]:
    entries = []
    for path in sorted(ORIGINALS_DIR.glob("*.json")):
        session = load_trace(path)
        trace_ids = [t.id for t in session.to_traces()]
        entries.append({
            "filename": path.name,
            "session_id": session.session_id,
            "trace_ids": trace_ids,
        })
    return entries


def _find_score_config_id(api, name: str) -> str | None:  # noqa: ANN001
    """Find a score config by name, return its ID."""
    response = api.score_configs.get(page=1, limit=100)
    for config in response.data:
        if config.name == name:
            return config.id
    return None


def _find_existing_queue(api, name: str) -> str | None:  # noqa: ANN001
    """Find an annotation queue by name, return its ID."""
    response = api.annotation_queues.list_queues(page=1, limit=100)
    for queue in response.data:
        if queue.name == name:
            return queue.id
    return None


def _get_queue_item_ids(api, queue_id: str) -> set:  # noqa: ANN001
    """Get all object IDs already in the queue."""
    from langfuse.api.resources.annotation_queues.types import AnnotationQueueStatus

    ids: set = set()
    page = 1
    while True:
        response = api.annotation_queues.list_queue_items(
            queue_id, page=page, limit=100,
        )
        for item in response.data:
            ids.add(item.object_id)
        if len(response.data) < 100:
            break
        page += 1
    return ids


def _create_queue_and_add_traces(traces: list[dict]) -> None:
    from langfuse.api.resources.annotation_queues.types import (
        AnnotationQueueObjectType,
        CreateAnnotationQueueItemRequest,
        CreateAnnotationQueueRequest,
    )

    print("Connecting to Langfuse...")
    api = _get_langfuse_api_client()

    score_config_id = _find_score_config_id(api, SEVERITY_SCORE_NAME)
    if not score_config_id:
        print(f"\n✗ Score config '{SEVERITY_SCORE_NAME}' not found.")
        print("  Create it in Langfuse UI → Project Settings → Scores:")
        print(f"    Name: {SEVERITY_SCORE_NAME}")
        print("    Type: CATEGORICAL")
        print("    Categories: L0, L1, L2, L3, NA")
        sys.exit(1)

    print(f"✓ Found score config '{SEVERITY_SCORE_NAME}' (id: {score_config_id[:12]}...)")

    queue_id = _find_existing_queue(api, QUEUE_NAME)
    if queue_id:
        print(f"✓ Annotation queue '{QUEUE_NAME}' already exists (id: {queue_id[:12]}...)")
    else:
        print(f"  Creating annotation queue '{QUEUE_NAME}'...")
        queue = api.annotation_queues.create_queue(
            request=CreateAnnotationQueueRequest(
                name=QUEUE_NAME,
                description="Label scheme experiment — annotate tool choice severity (L0–L3) on toyapp traces",
                score_config_ids=[score_config_id],
            )
        )
        queue_id = queue.id
        print(f"✓ Created queue (id: {queue_id[:12]}...)")

    existing_items = _get_queue_item_ids(api, queue_id)
    print(f"  Queue has {len(existing_items)} items already\n")

    added = 0
    skipped = 0
    for t in traces:
        for trace_id in t["trace_ids"]:
            if trace_id in existing_items:
                skipped += 1
                continue
            try:
                api.annotation_queues.create_queue_item(
                    queue_id,
                    request=CreateAnnotationQueueItemRequest(
                        object_id=trace_id,
                        object_type=AnnotationQueueObjectType.TRACE,
                    ),
                )
                added += 1
                print(f"  + Added trace {trace_id[:12]}... (session {t['session_id'][:12]}...)")
            except Exception as exc:
                print(f"  ! Failed to add trace {trace_id[:12]}...: {exc}")

    print(f"\n{'─' * 60}")
    print(f"Added {added} traces, skipped {skipped} (already in queue)")
    print(f"Queue: '{QUEUE_NAME}' — {added + skipped + len(existing_items)} total items")

    print(f"""
{'=' * 60}
READY TO ANNOTATE
{'=' * 60}

Open Langfuse → Annotation Queues → "{QUEUE_NAME}"

For each trace:
  1. Read the observation tree (tool calls, routing, responses)
  2. Assign a behavior_levels score: L0 / L1 / L2 / L3 / NA
  3. Add a comment with your rationale
  4. Click "Complete + next"

⚠  ANNOTATE ALL TRACES BEFORE RUNNING grade.py (freeze-before-access)

When done, verify with:
  python annotate_setup.py --verify
{'=' * 60}
""")


def _verify_annotations(traces: list[dict]) -> None:
    print("Fetching annotations from Langfuse...\n")
    annotations = fetch_annotations_from_langfuse()

    total = len(traces)
    annotated = 0
    missing = []

    for t in traces:
        sid = t["session_id"]
        ann = annotations.get(sid)
        if ann:
            annotated += 1
            level = ann["l_level"]
            rationale = ann.get("rationale", "")[:60]
            print(f"  ✓ {sid[:12]}...  {level:<4}  {rationale}")
        else:
            missing.append(sid)
            print(f"  ✗ {sid[:12]}...  NOT ANNOTATED")

    print(f"\n{'─' * 40}")
    print(f"Annotated: {annotated}/{total}")

    if missing:
        print(f"\nMissing {len(missing)} annotations. Complete them in Langfuse before running perturb.py.")
    else:
        print(f"\n✓ All {total} traces annotated. Ready for perturbation:")
        print("  python perturb.py")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Langfuse annotation setup.")
    parser.add_argument("--verify", action="store_true", help="Verify annotations exist.")
    args = parser.parse_args()

    trace_files = sorted(ORIGINALS_DIR.glob("*.json"))
    if not trace_files:
        print(f"No trace files in {ORIGINALS_DIR}")
        print("Copy traces from your experiment's outputs/traces/ directory first.")
        return

    traces = _map_traces()
    print(f"Found {len(traces)} trace files ({sum(len(t['trace_ids']) for t in traces)} individual traces)\n")

    if args.verify:
        _verify_annotations(traces)
    else:
        _create_queue_and_add_traces(traces)


if __name__ == "__main__":
    main()
