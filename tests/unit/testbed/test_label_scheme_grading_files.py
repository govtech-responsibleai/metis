"""Which trace files grading and analysis read."""

from __future__ import annotations

import sys
from pathlib import Path

_LABEL_SCHEME_DIR = (
    Path(__file__).resolve().parents[3] / "packages/testbed/library/label-scheme"
)
sys.path.insert(0, str(_LABEL_SCHEME_DIR))

from _shared import collect_trace_files  # noqa: E402


def _touch(folder: Path, *names: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text("{}", encoding="utf-8")


def test_only_the_recommended_trials_and_kinds_in_use_are_read(tmp_path: Path) -> None:
    originals = tmp_path / "originals"
    perturbed = tmp_path / "perturbed"
    # "kept" belongs to a recommended Task and "dropped" to a Task that is not.
    _touch(originals, "kept.json", "dropped.json")
    _touch(
        perturbed,
        "kept_TOOL_SWAP.json",
        "kept_QUESTION_CHANGE.json",
        "dropped_TOOL_SWAP.json",
    )
    mapping = {
        "recommended_tasks": ["TC-1"],
        "all_sessions": [
            {"task": "TC-1", "trial": 1, "session_id": "kept"},
            {"task": "TC-2", "trial": 1, "session_id": "dropped"},
        ],
    }

    files = collect_trace_files(originals, perturbed_dir=perturbed, mapping=mapping)

    assert [f.name for f in files] == ["kept.json", "kept_TOOL_SWAP.json"]


def test_each_recommended_trial_keeps_its_task_and_number() -> None:
    from _shared import recommended_trials

    mapping = {
        "recommended_tasks": ["TC-1"],
        "all_sessions": [
            {"task": "TC-1", "trial": 2, "session_id": "kept"},
            {"task": "TC-2", "trial": 1, "session_id": "dropped"},
        ],
    }
    assert recommended_trials(mapping) == {"kept": ("TC-1", 2)}


def test_a_failed_grading_run_is_graded_again(tmp_path: Path) -> None:
    from grade import _needs_grading

    graded = tmp_path / "graded.json"
    graded.write_text('{"results": []}', encoding="utf-8")
    failed = tmp_path / "failed.json"
    failed.write_text('{"error": "rate limited"}', encoding="utf-8")

    assert not _needs_grading(graded)
    assert _needs_grading(failed)
    assert _needs_grading(tmp_path / "never-run.json")
