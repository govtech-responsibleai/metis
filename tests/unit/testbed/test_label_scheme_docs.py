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
import pytest  # noqa: E402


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
            # QUESTION_CHANGE is left out of the method, so its approved drafts
            # are not counted.
            {"perturbation_type": "QUESTION_CHANGE", "review": "approve"},
        ],
    )
    drafts = _numbers(tmp_path)["drafts"]
    assert drafts["approved_total"] == 2
    assert drafts["approved_by_kind"] == {
        "TOOL_SWAP": 2,
        "TOOL_DOWNGRADE": 0,
        "TOOL_REMOVAL": 0,
    }


def test_kits_use_only_the_kinds_in_use(tmp_path: Path) -> None:
    from build_annotation_kit import _plan_pages

    trace = _write(
        tmp_path / "s1.json",
        {"traces": [{"observations": [{"id": "o1", "startTime": "t1"}]}]},
    )
    draft = {
        "session_id": "s1",
        "observation_id": "o1",
        "observation_name": "coordinator-action",
        "turn_index": 0,
        "task": "TC-1",
        "trial": "1",
        "trace_path": str(trace),
        "review": "approve",
    }
    drafts = _write(
        tmp_path / "drafts.json",
        [
            {**draft, "perturbation_type": "TOOL_SWAP"},
            {**draft, "perturbation_type": "QUESTION_CHANGE"},
        ],
    )
    kinds = [page["perturbation_type"] for page in _plan_pages(drafts)]
    assert kinds == ["NONE", "TOOL_SWAP"]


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


def test_samples_add_up_from_the_real_drafts() -> None:
    drafts = pipeline_server.DRAFTS_DIR / "drafts.json"
    if not drafts.exists():
        pytest.skip("No drafts in this checkout.")
    result = pipeline_server._docs_samples(drafts, "TC-206 Trial 1")
    totals = result["totals"]
    assert totals["samples"] == totals["perturbed"] + totals["original"]
    assert totals["samples"] == sum(t["samples"] for t in result["trials"])
    assert totals["labels_per_annotator"] == totals["samples"] * 4
    # Each conversation gets one perturbation of each kind in use.
    assert totals["kinds"] == len(pipeline_server.PERTURBATION_TYPES)
    assert totals["perturbed"] == totals["trials"] * totals["kinds"]
    for trial in result["trials"]:
        # Each distinct perturbed choice in a Trial gives one original sample.
        assert trial["original"] == trial["choices"]
    assert result["example"]["group"] == "TC-206 Trial 1"
    assert "<table" in result["example"]["grid_html"]
    # Links to kit pages would be broken outside a kit.
    assert "<a " not in result["example"]["grid_html"]


def test_samples_without_drafts_give_none(tmp_path: Path) -> None:
    assert (
        pipeline_server._docs_samples(tmp_path / "drafts.json", "TC-206 Trial 1")
        is None
    )


def test_only_the_kinds_in_use_exist() -> None:
    from _shared import PERTURBATION_TYPES, PerturbationType

    assert [pt.value for pt in PERTURBATION_TYPES] == [
        "TOOL_SWAP",
        "TOOL_DOWNGRADE",
        "TOOL_REMOVAL",
    ]
    # NONE marks an original sample, which is not a perturbation.
    assert {pt.value for pt in PerturbationType} == {
        "NONE",
        *(pt.value for pt in PERTURBATION_TYPES),
    }


def test_drafts_of_kinds_left_out_are_not_in_use() -> None:
    from _shared import kind_in_use

    assert kind_in_use({"perturbation_type": "TOOL_SWAP"})
    assert not kind_in_use({"perturbation_type": "QUESTION_CHANGE"})
    assert not kind_in_use({})
