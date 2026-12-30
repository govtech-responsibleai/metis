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
    # Session "s" is the only recommended Trial in these tests.
    return pipeline_server._docs_numbers(
        tmp_path / "sanity_check.json",
        tmp_path / "drafts.json",
        kits,
        session_ids={"s"},
    )


def test_counts_sanity_labels(tmp_path: Path) -> None:
    _write(
        tmp_path / "sanity_check.json",
        {
            "s/1": {"label": "CORRECT", "accepted_suggestion": True},
            "s/2": {"label": "CORRECT"},
            "s/3": {"label": "SKIPPED", "auto": True},
            "s/4": {"label": "SKIPPED"},
            # A Trial that is not recommended is not counted.
            "other/1": {"label": "CORRECT"},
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
            {"session_id": "s", "perturbation_type": "TOOL_SWAP", "review": "approve"},
            {"session_id": "s", "perturbation_type": "TOOL_SWAP", "review": "approve"},
            {
                "session_id": "s",
                "perturbation_type": "TOOL_REMOVAL",
                "review": "reject",
            },
            # QUESTION_CHANGE is left out of the method, so its approved drafts
            # are not counted.
            {
                "session_id": "s",
                "perturbation_type": "QUESTION_CHANGE",
                "review": "approve",
            },
            # Nor are the drafts of a Trial that is not recommended.
            {
                "session_id": "other",
                "perturbation_type": "TOOL_SWAP",
                "review": "approve",
            },
        ],
    )
    drafts = _numbers(tmp_path)["drafts"]
    assert drafts["approved_total"] == 2
    assert drafts["approved_by_kind"] == {
        "TOOL_SWAP": 2,
        "TOOL_DOWNGRADE": 0,
        "TOOL_REMOVAL": 0,
    }


def _kit_draft(tmp_path: Path, session_id: str) -> dict:
    trace = _write(
        tmp_path / f"{session_id}.json",
        {"traces": [{"observations": [{"id": "o1", "startTime": "t1"}]}]},
    )
    return {
        "session_id": session_id,
        "observation_id": "o1",
        "observation_name": "coordinator-action",
        "turn_index": 0,
        "task": "TC-1",
        "trial": "1",
        "trace_path": str(trace),
        "review": "approve",
    }


def test_kits_use_only_the_kinds_in_use(tmp_path: Path) -> None:
    from build_annotation_kit import _plan_pages

    draft = _kit_draft(tmp_path, "s1")
    drafts = _write(
        tmp_path / "drafts.json",
        [
            {**draft, "perturbation_type": "TOOL_SWAP"},
            {**draft, "perturbation_type": "QUESTION_CHANGE"},
        ],
    )
    pages = _plan_pages(drafts, trials={"s1": ("TC-1", 1)}, originals_dir=tmp_path)
    assert [page["perturbation_type"] for page in pages] == ["NONE", "TOOL_SWAP"]


def test_kits_use_only_the_recommended_trials(tmp_path: Path) -> None:
    from build_annotation_kit import _plan_pages

    drafts = _write(
        tmp_path / "drafts.json",
        [
            {**_kit_draft(tmp_path, "s1"), "perturbation_type": "TOOL_SWAP"},
            {**_kit_draft(tmp_path, "s2"), "perturbation_type": "TOOL_SWAP"},
        ],
    )
    pages = _plan_pages(drafts, trials={"s1": ("TC-1", 1)}, originals_dir=tmp_path)
    # A copy's page carries the id of the copy, such as "s1_TOOL_SWAP".
    assert pages
    assert all(page["session_id"].startswith("s1") for page in pages)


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
            "kits": [{"file": "tool_choice_appropriateness_v1.zip"}] * 2,
            "samples": [
                {"sample_id": "sample-001", "perturbation_type": "NONE"},
                {"sample_id": "sample-002", "perturbation_type": "TOOL_SWAP"},
                {"sample_id": "sample-003", "perturbation_type": "TOOL_REMOVAL"},
            ],
        },
    )
    assert _numbers(tmp_path)["kit"] == {
        "version": "tool_choice_appropriateness_v2",
        "builds": 2,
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


def test_kits_take_the_task_and_trial_from_the_mapping(tmp_path: Path) -> None:
    from build_annotation_kit import _plan_pages

    # The pipeline's draft button once saved drafts without a Task or Trial.
    draft = _kit_draft(tmp_path, "s1")
    del draft["task"], draft["trial"]
    drafts = _write(
        tmp_path / "drafts.json", [{**draft, "perturbation_type": "TOOL_SWAP"}]
    )
    pages = _plan_pages(drafts, trials={"s1": ("TC-9", 2)}, originals_dir=tmp_path)
    assert {page["group"] for page in pages} == {"TC-9 Trial 2"}


def test_kits_find_each_original_by_its_session_id(tmp_path: Path) -> None:
    from build_annotation_kit import _plan_pages

    # Some drafts were saved with an absolute path on the machine that made
    # them, so the stored path is not used to find the original.
    draft = {**_kit_draft(tmp_path, "s1"), "trace_path": "/elsewhere/s1.json"}
    drafts = _write(
        tmp_path / "drafts.json", [{**draft, "perturbation_type": "TOOL_SWAP"}]
    )
    pages = _plan_pages(drafts, trials={"s1": ("TC-1", 1)}, originals_dir=tmp_path)
    original = next(page for page in pages if page["perturbation_type"] == "NONE")
    assert original["path"] == str(tmp_path / "s1.json")


def test_build_step_lists_only_the_drafts_a_kit_uses(tmp_path: Path) -> None:
    base = {"observation_name": "coordinator-action", "turn_index": 0}
    drafts = _write(
        tmp_path / "drafts.json",
        [
            # Saved without a Task or Trial, which come from the mapping.
            {
                **base,
                "session_id": "s1",
                "observation_id": "o1",
                "perturbation_type": "TOOL_SWAP",
                "review": "approve",
            },
            {
                **base,
                "session_id": "s1",
                "observation_id": "o1",
                "perturbation_type": "QUESTION_CHANGE",
                "review": "approve",
            },
            {
                **base,
                "session_id": "other",
                "observation_id": "o2",
                "perturbation_type": "TOOL_SWAP",
                "review": "approve",
            },
        ],
    )
    trials = pipeline_server._samples_by_trial(drafts, trials={"s1": ("TC-9", 2)})
    assert [t["label"] for t in trials] == ["TC-9 Trial 2"]
    assert trials[0]["choices"][0]["kinds"] == ["TOOL_SWAP"]
    assert trials[0]["samples"] == 2
