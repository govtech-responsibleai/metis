"""Counts shown on the Grader Validation Pipeline's documentation pages."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_LABEL_SCHEME_DIR = (
    Path(__file__).resolve().parents[3] / "packages/testbed/library/label-scheme"
)
sys.path.insert(0, str(_LABEL_SCHEME_DIR))

import pipeline_server  # noqa: E402


def _write(path: Path, data: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _numbers(tmp_path: Path) -> dict:
    kits = tmp_path / "kits"
    kits.mkdir(exist_ok=True)
    return pipeline_server._docs_numbers(
        tmp_path / "sanity_check.json", tmp_path / "drafts.json", kits
    )


def test_counts_sanity_labels(tmp_path: Path) -> None:
    _write(
        tmp_path / "sanity_check.json",
        {
            "s/1": {"label": "CORRECT", "accepted_suggestion": True},
            "s/2": {"label": "CORRECT"},
            "s/3": {"label": "SKIPPED", "auto": True},
            "s/4": {"label": "SKIPPED"},
        },
    )
    assert _numbers(tmp_path)["sanity"] == {
        "correct": 2,
        "correct_from_suggestion": 1,
        "skipped_by_person": 1,
        "skipped_automatically": 1,
    }


def test_counts_only_approved_drafts(tmp_path: Path) -> None:
    _write(
        tmp_path / "drafts.json",
        [
            {"perturbation_type": "TOOL_SWAP", "review": "approve"},
            {"perturbation_type": "TOOL_SWAP", "review": "approve"},
            {"perturbation_type": "TOOL_REMOVAL", "review": "reject"},
        ],
    )
    drafts = _numbers(tmp_path)["drafts"]
    assert drafts["approved_total"] == 2
    assert drafts["approved_by_kind"] == {
        "TOOL_SWAP": 2,
        "TOOL_DOWNGRADE": 0,
        "TOOL_REMOVAL": 0,
        "QUESTION_CHANGE": 0,
    }


def test_kit_counts_from_latest_version(tmp_path: Path) -> None:
    kits = tmp_path / "kits"
    _write(
        kits / "tool_choice_appropriateness_v1" / "key.json",
        {"version": "tool_choice_appropriateness_v1", "kits": [], "samples": []},
    )
    _write(
        kits / "tool_choice_appropriateness_v2" / "key.json",
        {
            "version": "tool_choice_appropriateness_v2",
            "kits": [{"name": "annotator-1"}, {"name": "annotator-2"}],
            "samples": [
                {"sample_id": "sample-001", "perturbation_type": "NONE"},
                {"sample_id": "sample-002", "perturbation_type": "TOOL_SWAP"},
                {"sample_id": "sample-003", "perturbation_type": "TOOL_REMOVAL"},
            ],
        },
    )
    assert _numbers(tmp_path)["kit"] == {
        "version": "tool_choice_appropriateness_v2",
        "kits": 2,
        "samples": 3,
        "perturbed": 2,
        "original": 1,
    }


def test_missing_files_give_none(tmp_path: Path) -> None:
    assert _numbers(tmp_path) == {"sanity": None, "drafts": None, "kit": None}
