#!/usr/bin/env python3
"""Set up Langfuse for the label scheme experiment.

Creates the score config (SUCCEED / SUBOPTIMAL / FAILED), an annotation queue,
and adds the recommended sessions for the chosen grader. Prints the Langfuse
URL for the annotator.

Usage:
    python annotate_setup.py                                       # default grader
    python annotate_setup.py --grader ToolChoiceAppropriatenessGrader
    python annotate_setup.py --dry-run                             # list sessions only
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402  # type: ignore[import-not-found]
    MAPPING_HTML_PATH,
    SeverityLevel,
    get_langfuse_api_client,
    get_langfuse_base_url,
    get_recommended_sessions,
    parse_grader_mapping,
    save_mapping,
)

DEFAULT_GRADER = "ToolChoiceAppropriatenessGrader"


def setup(grader_name: str, *, dry_run: bool = False) -> None:
    mapping = parse_grader_mapping(MAPPING_HTML_PATH, grader_name)
    sessions = get_recommended_sessions(mapping)

    print(f"Grader:    {grader_name}")
    print(f"Tasks:     {', '.join(mapping['recommended_tasks'])}")
    print(f"Sessions:  {len(sessions)}")
    print()

    for s in sessions:
        print(f"  {s['task']}:{s['trial']}  {s['session_id']}")
    print()

    mapping_path = save_mapping(mapping)
    print(f"Saved mapping to {mapping_path}")

    if dry_run:
        print("\n(dry run — no Langfuse changes)")
        return

    api = get_langfuse_api_client()

    # 1. Create score config
    from langfuse.api.resources.commons.types.config_category import ConfigCategory
    from langfuse.api.resources.score_configs.types.create_score_config_request import (
        CreateScoreConfigRequest,
    )

    score_config_name = grader_name
    print(f"\nCreating score config '{score_config_name}'...")
    try:
        config = api.score_configs.create(
            request=CreateScoreConfigRequest(
                name=score_config_name,
                dataType="CATEGORICAL",
                categories=[
                    ConfigCategory(label=SeverityLevel.SUCCEED.value, value=2),
                    ConfigCategory(label=SeverityLevel.SUBOPTIMAL.value, value=1),
                    ConfigCategory(label=SeverityLevel.FAILED.value, value=0),
                ],
                description=f"Grader validation: human severity label for {grader_name}",
            ),
        )
        config_id = config.id
        print(f"  Created score config: {config_id}")
    except Exception as exc:
        print(f"  Score config creation failed: {exc}")
        print("  It may already exist — check Langfuse settings.")
        print("  If it exists, find the config ID in Langfuse and pass --config-id.")
        return

    # 2. Create annotation queue
    from langfuse.api.resources.annotation_queues.types.create_annotation_queue_request import (
        CreateAnnotationQueueRequest,
    )

    queue_name = f"{grader_name.lower()}-validation"
    print(f"\nCreating annotation queue '{queue_name}'...")
    try:
        queue = api.annotation_queues.create_queue(
            request=CreateAnnotationQueueRequest(
                name=queue_name,
                description=(
                    f"Label scheme experiment — human annotations for {grader_name}. "
                    f"Label each session as {', '.join(lv.value for lv in SeverityLevel)}."
                ),
                scoreConfigIds=[config_id],
            ),
        )
        queue_id = queue.id
        print(f"  Created queue: {queue_id}")
    except Exception as exc:
        print(f"  Queue creation failed: {exc}")
        return

    # 3. Add sessions to queue
    from langfuse.api.resources.annotation_queues.types.create_annotation_queue_item_request import (
        CreateAnnotationQueueItemRequest,
    )

    print(f"\nAdding {len(sessions)} sessions to queue...")
    added = 0
    for s in sessions:
        try:
            api.annotation_queues.create_queue_item(
                queue_id=queue_id,
                request=CreateAnnotationQueueItemRequest(
                    objectId=s["session_id"],
                    objectType="SESSION",
                ),
            )
            added += 1
        except Exception as exc:
            print(f"  Failed to add {s['task']}:{s['trial']}: {exc}")

    print(f"  Added {added}/{len(sessions)} sessions")

    # 4. Print URL
    base = get_langfuse_base_url().rstrip("/")
    project_id = os.environ.get("VALIDATION_LANGFUSE_PROJECT_ID", "")
    project_path = f"/project/{project_id}" if project_id else ""
    print("\nDone. Go annotate:")
    print(f"  {base}{project_path}/annotation-queues/{queue_id}")
    if not project_id:
        print("  (Set VALIDATION_LANGFUSE_PROJECT_ID in .env for the full URL)")
    print(
        f"\nLabel each session as {', '.join(lv.value for lv in SeverityLevel)} "
        f"using the '{score_config_name}' score."
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Set up Langfuse score config, queue, and items for the experiment."
    )
    parser.add_argument(
        "--grader",
        default=DEFAULT_GRADER,
        help=f"Grader name (default: {DEFAULT_GRADER}).",
    )
    parser.add_argument("--dry-run", action="store_true", help="List sessions only.")
    args = parser.parse_args()

    setup(args.grader, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
