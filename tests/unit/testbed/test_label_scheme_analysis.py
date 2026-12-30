"""How the analysis turns grader results and answer sheets into measures."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

_LABEL_SCHEME_DIR = (
    Path(__file__).resolve().parents[3] / "packages/testbed/library/label-scheme"
)
sys.path.insert(0, str(_LABEL_SCHEME_DIR))

import analyse  # noqa: E402

from metis.library.taxonomy import JudgmentForm  # noqa: E402


def _result(*scores: float | None) -> dict[str, Any]:
    """A saved grader result with one entry per choice, the choices numbered from 1."""
    return {
        "results": [
            {"score": s, "scope": f"turn:{i}/observation:obs-{i}"}
            for i, s in enumerate(scores, start=1)
        ]
    }


def _sample(session_id: str, observation_id: str, kind: str = "NONE") -> dict[str, str]:
    return {
        "session_id": session_id,
        "observation_id": observation_id,
        "perturbation_type": kind,
    }


def _metrics(
    samples: list[dict[str, Any]], results: dict[str, dict[str, Any]], **kwargs: Any
) -> dict[str, Any]:
    return analyse._compute_metrics(
        JudgmentForm.BINARY,
        samples,
        results,
        kwargs.pop("stability", {}),
        kwargs.pop("human", None),
        kwargs.pop("key_map", None),
        **kwargs,
    )


def test_a_sample_is_scored_on_its_own_choice_only() -> None:
    result = _result(1.0, 0.0, 1.0)

    assert analyse._choice_score(result, "obs-2") == 0.0
    assert analyse._choice_score(result, "obs-9") is None


def test_a_late_change_counts_as_much_as_an_early_one() -> None:
    # Both copies break one choice. The late one keeps five good choices before
    # it, which an average over the conversation would have hidden.
    samples = [
        _sample("s1", "obs-1"),
        _sample("s1_TOOL_SWAP", "obs-1", "TOOL_SWAP"),
        _sample("s2", "obs-6"),
        _sample("s2_TOOL_SWAP", "obs-6", "TOOL_SWAP"),
    ]
    results = {
        "s1": _result(1.0),
        "s1_TOOL_SWAP": _result(0.0),
        "s2": _result(1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
        "s2_TOOL_SWAP": _result(1.0, 1.0, 1.0, 1.0, 1.0, 0.0),
    }

    discrimination = _metrics(samples, results)["discrimination"]

    assert discrimination["per_type_means"]["TOOL_SWAP"] == 0.0
    assert discrimination["per_type_gaps"]["TOOL_SWAP"] == 1.0


def test_results_that_are_not_samples_are_reported_and_never_counted() -> None:
    samples = [_sample("s1", "obs-1"), _sample("s1_TOOL_SWAP", "obs-1", "TOOL_SWAP")]
    results = {
        "s1": _result(1.0),
        # A copy of a kind no longer in use, left over from an earlier run.
        "s1_QUESTION_CHANGE": _result(0.0),
    }

    metrics = _metrics(samples, results)

    assert metrics["discrimination"]["none_mean"] == 1.0
    assert metrics["total_cases"] == 1
    assert metrics["results_not_in_samples"] == ["s1_QUESTION_CHANGE"]
    assert metrics["samples_without_result"] == ["s1_TOOL_SWAP/obs-1"]


def test_verdicts_are_counted_once_per_sample() -> None:
    samples = [_sample("s1", "obs-2")]
    metrics = _metrics(samples, {"s1": _result(1.0, 0.0, 1.0)})

    assert metrics["verdict_distribution"] == {"fail": 1}


def test_stability_reads_each_sample_on_its_own_choice() -> None:
    samples = [_sample("s1", "obs-2")]
    stability = {"s1": [_result(1.0, 0.0), _result(0.0, 0.0)]}

    metrics = _metrics(samples, {"s1": _result(1.0, 0.0)}, stability=stability)

    assert metrics["stability"]["cases_tested"] == 1
    assert metrics["stability"]["flip_cases"] == 0


def test_the_grader_is_compared_with_people_on_the_sample_choice() -> None:
    samples = [_sample("s1", "obs-2")]
    key_map = {"sample-001": {"session_id": "s1", "observation_id": "obs-2"}}
    human = {
        "sample-001": [
            {"annotator": "a", "verdict_binary": "fail"},
            {"annotator": "b", "verdict_binary": "fail"},
        ]
    }

    metrics = _metrics(samples, {"s1": _result(1.0, 0.0)}, human=human, key_map=key_map)

    assert metrics["human"]["grader_agreement"] == 1.0


def test_an_incorrect_original_choice_is_told_apart_from_its_neighbours() -> None:
    samples = [_sample("s1", "obs-1"), _sample("s1", "obs-2")]
    metrics = _metrics(
        samples,
        {"s1": _result(1.0, 0.0)},
        incorrect_choices={"s1/obs-2"},
    )

    breakdown = metrics["none_breakdown"]
    assert breakdown["all_correct_count"] == 1
    assert breakdown["has_incorrect_count"] == 1
    assert breakdown["has_incorrect_mean"] == 0.0


def test_alpha_for_two_coders_matches_the_formula() -> None:
    # The coincidence counts are a-a 2, a-b 2, b-b 4, so 3 a values and 5 b
    # values. Observed disagreement is 2/8 and expected is 30/56.
    items = [["a", "a"], ["a", "b"], ["b", "b"], ["b", "b"]]

    alpha = analyse._krippendorff_alpha_nominal(items)

    assert alpha == pytest.approx(1 - (2 / 8) / (30 / 56))


def test_alpha_matches_krippendorffs_worked_example() -> None:
    # Four coders and twelve units with missing values, from Krippendorff (2011),
    # "Computing Krippendorff's Alpha-Reliability". The nominal alpha is 0.743.
    n = None
    coders = [
        [1, 2, 3, 3, 2, 1, 4, 1, 2, n, n, n],
        [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, n, 3],
        [n, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, n],
        [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, n],
    ]
    items = [[None if c[u] is None else str(c[u]) for c in coders] for u in range(12)]

    alpha = analyse._krippendorff_alpha_nominal(items)

    assert alpha == pytest.approx(0.743, abs=0.0005)


def test_two_sheets_with_one_name_stop_the_analysis(tmp_path: Path) -> None:
    # Two people who give the same name would be merged into one annotator.
    for file_name in ("first.csv", "second.csv"):
        (tmp_path / file_name).write_text(
            "sample_id,annotator,kit_version,verdict_binary\nsample-001,Alex,v7,pass\n",
            encoding="utf-8",
        )

    with pytest.raises(SystemExit, match="Alex"):
        analyse._load_human_annotations(tmp_path, "v7")
