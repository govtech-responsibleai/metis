"""Check the queue of the pairings, the matcher, and the Profile match."""

from __future__ import annotations

import io
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml
from rich.console import Console
from typer.testing import CliRunner

from metis.core.profile import Behaviour, Criterion, Feature, Target
from metis.core.specification import Specification
from metis.testbed.wizard.annotation import (
    AnnotationItem,
    AnnotationQueue,
    labels_path,
    read_labels,
    read_queue,
    save_label,
)
from metis.testbed.wizard.calculation import FolderScores
from metis.testbed.wizard.cli import app
from metis.testbed.wizard.contracts import (
    EvaluationRecord,
    EvaluationRequest,
    Matcher,
    ProfileMatch,
    WizardInput,
    WizardState,
)
from metis.testbed.wizard.embeddings import text_hash
from metis.testbed.wizard.evaluation import OneShotInteraction, run_evaluation
from metis.testbed.wizard.matcher import (
    MATCHER_ANSWERS,
    decide_pairings,
    read_matcher,
    run_pairings,
    select_matcher,
    write_matcher,
)
from metis.testbed.wizard.matching_benchmark import (
    JUDGE_CALLS,
    CallUsage,
    JudgeModel,
    MethodAnswers,
    annotator_labels,
    render_item,
    source_for,
)
from metis.testbed.wizard.profile_match import (
    NO_MATCHER,
    NOT_REPORTED,
    at_cutoff,
    pooled_profile_match,
    print_profile_match,
    profile_match,
)
from metis.testbed.wizard.scoring import compare_specifications
from metis.testbed.wizard.similarity_threshold import (
    Pairing,
    best_cutoff,
    build_queue,
    labelled_pairings,
    sample_pairings,
    shown_texts,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from metis.testbed.wizard.contracts import ReasoningEffort
    from metis.testbed.wizard.matching_benchmark import AnswerSource, Method, Prompt

REFUND_SIMILARITY = {
    ("Refunds", "Refund status"): 0.9,
    ("Opening hours", "Delivery"): 0.2,
    ("States the status", "Reports the status"): 0.6,
    ("Correct", "Accurate"): 0.8,
}


class FixedSimilarity:
    """Give each pair of item names its invented similarity, and 0.0 to the rest."""

    def __init__(self, pairs: dict[tuple[str, str], float]) -> None:
        self._pairs = pairs

    def matrix(self, left: list[str], right: list[str]) -> list[list[float]]:
        return [
            [self._pairs.get((a.split("\n")[0], b.split("\n")[0]), 0.0) for b in right]
            for a in left
        ]


def _specification(features: dict[str, dict[str, list[str]]]) -> Specification:
    """Build a Specification from Feature names, Expected Behaviour names, and Criterion names."""
    return Specification(
        target=Target(
            name="Invented", users="Testers", description="An invented target."
        ),
        features=[
            Feature(
                id=f"F-{feature}",
                name=feature,
                description=f"About {feature}.",
                behaviours=[
                    Behaviour(
                        id=f"EB-{behaviour}",
                        name=behaviour,
                        description=f"About {behaviour}.",
                        measured=True,
                        criteria=[
                            Criterion(
                                id=f"AC-{criterion}",
                                name=criterion,
                                description=f"About {criterion}.",
                            )
                            for criterion in criteria
                        ],
                    )
                    for behaviour, criteria in behaviours.items()
                ],
            )
            for feature, behaviours in features.items()
        ],
    )


def test_a_pairing_is_a_match_only_at_or_above_the_threshold() -> None:
    reference = _specification({"Refunds": {}, "Opening hours": {}})
    generated = _specification({"Refund status": {}, "Delivery": {}})
    similarity = FixedSimilarity(
        {("Refunds", "Refund status"): 0.7, ("Opening hours", "Delivery"): 0.3}
    )

    features = compare_specifications(generated, reference, similarity).features

    assert len(features.matches) == 2
    assert profile_match(features, at_cutoff(0.7)) == ProfileMatch(
        matched=1, reference_count=2, generated_count=2, recall=0.5, precision=0.5
    )
    assert profile_match(features, at_cutoff(0.71)).matched == 0


def test_expected_behaviours_pair_by_the_similarity_of_their_texts() -> None:
    reference = _specification({"Refunds": {"States the status": []}})
    generated = _specification(
        {"Refunds": {"Reports the status": [], "Greets the user": []}}
    )
    reports, _greets = generated.behaviours()
    reports.measured = False
    similarity = FixedSimilarity(
        {
            ("Refunds", "Refunds"): 1.0,
            ("States the status", "Reports the status"): 0.9,
            ("States the status", "Greets the user"): 0.6,
        }
    )

    behaviours = compare_specifications(generated, reference, similarity).behaviours

    (match,) = behaviours.matches
    assert (match.generated_id, match.similarity) == ("EB-Reports the status", 0.9)
    assert profile_match(behaviours, at_cutoff(0.8)) == ProfileMatch(
        matched=1, reference_count=1, generated_count=2, recall=1.0, precision=0.5
    )


def test_criteria_are_matched_inside_paired_expected_behaviours() -> None:
    reference = _specification(
        {"Refunds": {"States the status": ["Correct", "Polite"]}}
    )
    generated = _specification({"Refunds": {"States the status": ["Accurate"]}})
    similarity = FixedSimilarity(
        {
            ("Refunds", "Refunds"): 1.0,
            ("States the status", "States the status"): 1.0,
            ("Correct", "Accurate"): 0.8,
        }
    )

    criteria = compare_specifications(generated, reference, similarity).criteria

    assert profile_match(criteria, at_cutoff(0.6)) == ProfileMatch(
        matched=1, reference_count=2, generated_count=1, recall=0.5, precision=1.0
    )


def test_a_reference_item_that_is_split_in_two_matches_one_generated_item() -> None:
    reference = _specification({"Refunds": {}})
    generated = _specification({"Refund status": {}, "Refund amount": {}})
    similarity = FixedSimilarity(
        {("Refunds", "Refund status"): 0.8, ("Refunds", "Refund amount"): 0.7}
    )

    features = compare_specifications(generated, reference, similarity).features

    assert profile_match(features, at_cutoff(0.6)) == ProfileMatch(
        matched=1, reference_count=1, generated_count=2, recall=1.0, precision=0.5
    )
    assert profile_match(features, at_cutoff(0.9)).recall == 0.0


def test_the_profile_match_of_several_cases_pools_their_items() -> None:
    pooled = pooled_profile_match(
        [
            ProfileMatch(matched=1, reference_count=2, generated_count=1),
            ProfileMatch(matched=5, reference_count=6, generated_count=11),
        ]
    )

    assert pooled == ProfileMatch(
        matched=6, reference_count=8, generated_count=12, recall=0.75, precision=0.5
    )


def test_a_level_with_no_items_has_no_profile_match_value() -> None:
    empty = _specification({})

    features = compare_specifications(empty, empty, FixedSimilarity({})).features

    assert profile_match(features, at_cutoff(0.5)) == ProfileMatch(
        matched=0, reference_count=0, generated_count=0, recall=None, precision=None
    )


def _save_run(
    results: Path,
    run_id: str,
    case: str = "invented-case",
    *,
    embedding_model: str = "invented-embedding-model",
) -> Path:
    """Save what a run keeps for one case, scored with invented similarities."""
    reference = _specification(
        {"Refunds": {"States the status": ["Correct"]}, "Opening hours": {}}
    )
    generated = _specification(
        {"Refund status": {"Reports the status": ["Accurate"]}, "Delivery": {}}
    )
    run = results / "invented-wizard" / "v1" / run_id
    case_root = run / "cases" / case
    case_root.mkdir(parents=True)
    reference_path = results / f"{case}-reference.yaml"
    generated_path = case_root / "generated-specification.yaml"
    for path, specification in (
        (reference_path, reference),
        (generated_path, generated),
    ):
        path.write_text(yaml.safe_dump(specification.model_dump(mode="json")))
    (case_root / "generated-specification.scores.json").write_text(
        FolderScores(
            specification=str(generated_path),
            specification_hash=text_hash(generated_path.read_text()),
            reference=str(reference_path),
            reference_hash=text_hash(reference_path.read_text()),
            embedding_model=embedding_model,
            endpoint_hash="invented-endpoint",
            scores=compare_specifications(
                generated, reference, FixedSimilarity(REFUND_SIMILARITY)
            ),
            behaviour_analysis={},
        ).model_dump_json()
    )
    return run


def _pairing(level: str, case: str, number: int, similarity: float) -> Pairing:
    return Pairing(
        run="v1.run",
        case=case,
        level=level,
        reference_id=f"{case}-reference-{number}",
        generated_id=f"{case}-generated-{number}",
        similarity=similarity,
        embedding_model="invented-embedding-model",
        reference={"Feature": f"{level} {case} reference {number}"},
        generated={"Feature": f"{level} {case} generated {number}"},
    )


def test_the_queue_shows_the_texts_of_each_pairing_and_hides_its_similarity(
    tmp_path: Path,
) -> None:
    run = _save_run(tmp_path / "results", "20261201T000000Z")
    annotations = tmp_path / "annotations"

    result = CliRunner().invoke(
        app, ["check", "matcher", "queue", str(run), "--annotations", str(annotations)]
    )

    assert result.exit_code == 0, result.output
    queue = read_queue(annotations / "similarity-pairs.queue.json")
    assert queue.check == "similarity_pairs"
    items = {item.id: item for item in queue.items}
    assert set(items) == {
        "v1.20261201T000000Z.invented-case.features.F-Refunds.F-Refund status",
        "v1.20261201T000000Z.invented-case.features.F-Opening hours.F-Delivery",
        "v1.20261201T000000Z.invented-case.behaviours."
        "EB-States the status.EB-Reports the status",
        "v1.20261201T000000Z.invented-case.criteria.AC-Correct.AC-Accurate",
    }
    criterion = items[
        "v1.20261201T000000Z.invented-case.criteria.AC-Correct.AC-Accurate"
    ]
    assert criterion.content == {
        "reference": {
            "Criterion": "Correct",
            "Description": "About Correct.",
            "In the Expected Behaviour": "States the status",
        },
        "generated": {
            "Criterion": "Accurate",
            "Description": "About Accurate.",
            "In the Expected Behaviour": "Reports the status",
        },
    }
    assert criterion.metadata == {
        "run": "v1.20261201T000000Z",
        "case": "invented-case",
        "level": "criteria",
        "reference_id": "AC-Correct",
        "generated_id": "AC-Accurate",
        "similarity": 0.8,
        "embedding_model": "invented-embedding-model",
    }


def test_the_sample_covers_the_levels_the_similarity_range_and_the_cases() -> None:
    pairings = [
        _pairing(level, case, number, similarity)
        for level in ("features", "behaviours", "criteria")
        for case in ("case-a", "case-b")
        for number, similarity in enumerate([0.1, 0.3, 0.5, 0.7, *[0.9] * 40])
    ]

    sample = sample_pairings(pairings, 30, seed=7)

    assert len(sample) == 30
    assert Counter(pairing.level for pairing in sample) == {
        "features": 10,
        "behaviours": 10,
        "criteria": 10,
    }
    assert Counter(pairing.similarity for pairing in sample) == {
        0.1: 6,
        0.3: 6,
        0.5: 6,
        0.7: 6,
        0.9: 6,
    }
    assert Counter(pairing.case for pairing in sample) == {"case-a": 15, "case-b": 15}
    assert sample == sample_pairings(pairings, 30, seed=7)
    assert sample != sample_pairings(pairings, 30, seed=8)


def test_the_sample_does_not_order_the_pairings_by_similarity() -> None:
    pairings = [
        _pairing("features", "case-a", number, number / 100) for number in range(100)
    ]

    similarities = [
        pairing.similarity for pairing in sample_pairings(pairings, 50, seed=0)
    ]

    assert similarities != sorted(similarities)
    assert similarities != sorted(similarities, reverse=True)


def test_a_pairing_that_two_runs_repeat_is_in_the_queue_one_time(
    tmp_path: Path,
) -> None:
    runs = [
        _save_run(tmp_path / "results", "20261201T000000Z"),
        _save_run(tmp_path / "results", "20261202T000000Z"),
    ]

    queue = build_queue(runs, size=50, seed=0)

    assert len(queue.items) == 4


def test_a_queue_takes_its_pairings_from_one_embedding_model(tmp_path: Path) -> None:
    runs = [
        _save_run(tmp_path / "results", "20261201T000000Z"),
        _save_run(
            tmp_path / "results", "20261202T000000Z", embedding_model="another-model"
        ),
    ]

    with pytest.raises(ValueError, match="more than one embedding model"):
        build_queue(runs, size=50, seed=0)


def test_a_queue_is_refused_when_the_reference_changed_after_the_run(
    tmp_path: Path,
) -> None:
    run = _save_run(tmp_path / "results", "20261201T000000Z")
    reference = tmp_path / "results" / "invented-case-reference.yaml"
    reference.write_text(reference.read_text() + "\n# edited\n")

    with pytest.raises(ValueError, match="changed after the run scored it"):
        build_queue([run], size=50, seed=0)


def test_an_existing_queue_is_not_replaced(tmp_path: Path) -> None:
    run = _save_run(tmp_path / "results", "20261201T000000Z")
    arguments = ["check", "matcher", "queue", str(run), "--annotations", str(tmp_path)]
    assert CliRunner().invoke(app, arguments).exit_code == 0
    queue_path = tmp_path / "similarity-pairs.queue.json"
    first = queue_path.read_text()

    result = CliRunner().invoke(app, [*arguments, "--seed", "3"])

    assert result.exit_code == 2
    assert queue_path.read_text() == first


def test_the_best_cutoff_has_the_fewest_errors_on_the_labels() -> None:
    scored = [
        (0.2, False),
        (0.4, False),
        (0.5, True),
        (0.6, False),
        (0.7, True),
        (0.9, True),
    ]

    assert best_cutoff(scored) == 0.7


def test_the_best_cutoff_is_the_higher_one_when_two_have_the_same_errors() -> None:
    assert best_cutoff([(0.3, False), (0.5, True), (0.6, False), (0.8, True)]) == 0.8


def test_the_best_cutoff_can_be_one_when_no_score_separates_the_labels() -> None:
    assert best_cutoff([(0.4, False), (0.9, False), (0.6, True)]) == 1.0


def test_no_cutoff_is_found_when_every_label_has_the_same_answer() -> None:
    with pytest.raises(ValueError, match="at least one pairing"):
        best_cutoff([(0.3, True), (0.8, True)])


def test_only_a_pairing_whose_annotators_agree_counts_as_labelled(
    tmp_path: Path,
) -> None:
    run = _save_run(tmp_path / "results", "20261201T000000Z")
    queue = build_queue([run], size=50, seed=0)
    queue_path = tmp_path / "similarity-pairs.queue.json"
    queue_path.write_text(queue.model_dump_json())
    by_level = {item.metadata["level"]: item.id for item in queue.items}
    for annotator, answers in (
        ("annotator-1", {"features": True, "behaviours": True}),
        ("annotator-2", {"features": True, "behaviours": False}),
    ):
        for level, same_item in answers.items():
            save_label(
                queue_path,
                item_id=by_level[level],
                annotator=annotator,
                answers={"same_item": same_item},
            )

    labelled, disagreed = labelled_pairings(
        read_queue(queue_path), read_labels(labels_path(queue_path))
    )

    assert [
        (item.item_id, item.run, item.level, item.same_item) for item in labelled
    ] == [(by_level["features"], "v1.20261201T000000Z", "features", True)]
    assert disagreed == 1


REFERENCE = {"Refunds": {"States the status": ["Correct"]}, "Opening hours": {}}
GENERATED = {"Refund status": {"Reports the status": ["Accurate"]}, "Delivery": {}}
RUNS = ("v1.run-1", "v1.run-2", "v1.run-3")
SELECTED_AT = datetime(2026, 12, 1, tzinfo=UTC)


def _labelled_queue(folder: Path) -> Path:
    """Write a queue of six pairings over three runs, with the labels of two annotators.

    Each pairing gets an invented similarity. The labels of `annotator-1` are the
    answers below, and `annotator-2` says no to every pairing.
    """
    pairings = {
        RUNS[0]: [(0.9, True), (0.3, False)],
        RUNS[1]: [(0.8, True), (0.5, False)],
        RUNS[2]: [(0.6, True), (0.7, False)],
    }
    items = [
        AnnotationItem(
            id=f"{run}.{number}",
            content={
                "reference": {"Feature": f"{run} reference {number}"},
                "generated": {"Feature": f"{run} generated {number}"},
            },
            metadata={
                "run": run,
                "case": "invented-case",
                "level": "features",
                "reference_id": "R",
                "generated_id": "G",
                "similarity": similarity,
                "embedding_model": "invented-embedding-model",
            },
        )
        for run, scored in pairings.items()
        for number, (similarity, _) in enumerate(scored)
    ]
    folder.mkdir(parents=True, exist_ok=True)
    queue_path = folder / "similarity-pairs.queue.json"
    queue_path.write_text(
        AnnotationQueue(check="similarity_pairs", items=items).model_dump_json()
    )
    for run, scored in pairings.items():
        for number, (_, same_item) in enumerate(scored):
            for annotator, answer in (
                ("annotator-1", same_item),
                ("annotator-2", False),
            ):
                save_label(
                    queue_path,
                    item_id=f"{run}.{number}",
                    annotator=annotator,
                    answers={"same_item": answer},
                )
    return queue_path


def test_the_selected_cutoff_is_fitted_on_all_labels_of_the_annotator(
    tmp_path: Path,
) -> None:
    queue_path = _labelled_queue(tmp_path)
    queue = read_queue(queue_path)
    labels = annotator_labels(queue, read_labels(labels_path(queue_path)))

    matcher = select_matcher(
        "embedding-threshold",
        "person",
        queue,
        "annotator-1",
        labels["annotator-1"],
        {},
        queue_name=queue_path.name,
        now=SELECTED_AT,
    )

    # All six labels give the cut-off 0.8, with one error. Each held-out run is
    # decided with the cut-off of the other two runs, with two errors in all.
    assert matcher.cutoff == 0.8
    assert matcher.agreement == pytest.approx(4 / 6)
    assert matcher.model_dump(exclude={"cutoff", "agreement"}) == {
        "method": "embedding-threshold",
        "prompt": "person",
        "model": None,
        "effort": None,
        "embedding_model": "invented-embedding-model",
        "queue": "similarity-pairs.queue.json",
        "annotator": "annotator-1",
        "labelled_pairings": 6,
        "selected_at": SELECTED_AT,
    }


def test_selecting_the_matcher_saves_the_matcher_of_one_annotator(
    tmp_path: Path,
) -> None:
    queue_path = _labelled_queue(tmp_path / "annotations")
    output = tmp_path / "matcher.json"
    result = CliRunner().invoke(
        app,
        [
            "check",
            "matcher",
            "select",
            "--method",
            "embedding-threshold",
            "--annotator",
            "annotator-1",
            "--annotations",
            str(queue_path.parent),
            "--cache",
            str(tmp_path / "cache"),
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 0, result.output
    matcher = read_matcher(output)
    assert matcher is not None
    assert (matcher.annotator, matcher.cutoff) == ("annotator-1", 0.8)


def test_a_selected_judge_keeps_the_effort_of_the_benchmark(tmp_path: Path) -> None:
    queue_path = _labelled_queue(tmp_path)
    queue = read_queue(queue_path)
    labels = annotator_labels(queue, read_labels(labels_path(queue_path)))
    calls = {item.id: (True,) * JUDGE_CALLS for item in queue.items}

    matcher = select_matcher(
        "judge.claude-opus-5-5",
        "person",
        queue,
        "annotator-1",
        labels["annotator-1"],
        {("judge.claude-opus-5-5", "person"): MethodAnswers(calls=calls)},
        queue_name=queue_path.name,
        now=SELECTED_AT,
    )

    assert (matcher.model, matcher.effort, matcher.cutoff) == (
        "bedrock.claude-opus-5-5",
        "medium",
        None,
    )


def _matcher(
    method: str = "embedding-threshold",
    *,
    prompt: str = "person",
    model: str | None = None,
    effort: ReasoningEffort | None = None,
    cutoff: float | None = 0.7,
    embedding_model: str = "invented-embedding-model",
) -> Matcher:
    return Matcher(
        method=method,
        prompt=prompt,
        model=model,
        effort=effort,
        cutoff=cutoff,
        embedding_model=embedding_model,
        queue="similarity-pairs.queue.json",
        annotator="annotator-1",
        labelled_pairings=50,
        agreement=0.92,
        selected_at=SELECTED_AT,
    )


def test_the_saved_matcher_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "annotations" / "matcher.json"
    assert read_matcher(path) is None
    judge = _matcher(
        "judge.gpt-6-1-sol", model="bedrock.gpt-6.1-sol", effort="medium", cutoff=None
    )

    write_matcher(path, judge)

    assert read_matcher(path) == judge


def test_a_matcher_file_without_an_effort_loads_with_no_effort(tmp_path: Path) -> None:
    path = tmp_path / "matcher.json"
    path.write_text(_matcher().model_dump_json(exclude={"effort"}))

    matcher = read_matcher(path)

    assert matcher is not None
    assert matcher.effort is None


class InventedWizard:
    """Return one invented Specification for every case."""

    name = "invented-wizard"

    def start(self, evidence: WizardInput) -> WizardState:
        return WizardState(
            raw=None,
            specification=_specification(GENERATED),
            outcome="awaiting_response",
            stage="clarify",
            pending={"type": "chat"},
        )

    def respond(self, state: WizardState, response: object) -> WizardState:
        raise AssertionError("The Interview is skipped.")

    def end(self, state: WizardState) -> WizardState:
        return WizardState(
            raw=None, specification=state.specification, outcome="done", stage="done"
        )


class InventedEmbedder:
    model = "invented-embedding-model"
    endpoint_hash = "invented-endpoint"

    def embed(self, text: str) -> list[float]:
        return [float(len(text)), 1.0]


class InventedSource:
    """Answer from the name of the generated item, and keep each text it reads."""

    effort = None
    instructions = "Same item?"

    def __init__(
        self, model: str, answers: dict[str, list[float] | list[bool]]
    ) -> None:
        self.model = model
        self._answers = answers
        self.calls = len(next(iter(answers.values())))
        self.sent: list[str] = []
        self._given: Counter[str] = Counter()

    def answer(self, text: str) -> tuple[float | bool, CallUsage]:
        self.sent.append(text)
        # The first line of the Generated block names the generated item.
        name = text.split("Generated")[1].split("\n")[1].split(": ", 1)[1]
        answer = self._answers[name][self._given[text]]
        self._given[text] += 1
        return answer, CallUsage(seconds=1.0)


def _no_call(method: Method, prompt: Prompt, env: Mapping[str, str]) -> InventedSource:
    raise AssertionError("The matcher makes no call.")


def _write_case(tmp_path: Path) -> Path:
    case = tmp_path / "cases" / "invented-case"
    (case / "inputs/full").mkdir(parents=True)
    (case / "outputs/reference").mkdir(parents=True)
    (case / "inputs/full/prompt.md").write_text("An invented product.")
    (case / "outputs/reference/specification.yaml").write_text(
        yaml.safe_dump(_specification(REFERENCE).model_dump(mode="json"))
    )
    config = tmp_path / "cases" / "config.yaml"
    config.write_text(
        yaml.safe_dump(
            {
                "id": "invented",
                "version": 1,
                "component": "wizard",
                "cases": ["invented-case"],
            }
        )
    )
    return config


def _run(
    tmp_path: Path,
    *,
    matcher: Matcher | None,
    embedded: bool = False,
    sources: Callable[[Method, Prompt, Mapping[str, str]], AnswerSource] = _no_call,
    env: Mapping[str, str] | None = None,
) -> tuple[EvaluationRecord, Path]:
    return run_evaluation(
        EvaluationRequest(
            config_path=_write_case(tmp_path),
            results_root=tmp_path / "results",
            target_version="v1",
        ),
        target=InventedWizard(),
        interaction=OneShotInteraction(),
        similarity=None if embedded else FixedSimilarity(REFUND_SIMILARITY),
        matcher=matcher,
        env=env,
        sources=sources,
        clock=lambda: SELECTED_AT,
    )


def _printed(record: EvaluationRecord, monkeypatch: pytest.MonkeyPatch) -> str:
    stream = io.StringIO()
    monkeypatch.setattr(
        "metis.testbed.wizard.profile_match.console", Console(file=stream, width=200)
    )
    print_profile_match(record, lambda value: f"{value:.3f}")
    return stream.getvalue()


def _matched(record: EvaluationRecord) -> dict[str, int]:
    return {level: match.matched for level, match in record.profile_match.items()}


def test_an_embedding_threshold_counts_the_matches_at_its_cutoff_with_no_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record, output = _run(tmp_path, matcher=_matcher())

    half = ProfileMatch(
        matched=1, reference_count=2, generated_count=2, recall=0.5, precision=0.5
    )
    expected = {
        "features": half,
        "behaviours": ProfileMatch(
            matched=0, reference_count=1, generated_count=1, recall=0.0, precision=0.0
        ),
        "criteria": ProfileMatch(
            matched=1, reference_count=1, generated_count=1, recall=1.0, precision=1.0
        ),
    }
    assert record.matcher == _matcher()
    assert record.cases[0].profile_match == expected
    assert record.profile_match == expected
    assert not (output / MATCHER_ANSWERS).exists()
    saved = EvaluationRecord.model_validate_json((output / "run.json").read_text())
    assert saved == record
    report = (output / "report.md").read_text()
    assert "`embedding-threshold` with the prompt `person`" in report
    assert "at or above the cut-off 0.700" in report
    assert "held-out agreement with the person is 92.0%" in report
    assert "| invented-case | 0.500 | 0.500 | 0.000 | 0.000 | 1.000 | 1.000 |" in report
    assert (
        "| All cases, items pooled | 0.500 | 0.500 | 0.000 | 0.000 | 1.000 | 1.000 |"
        in report
    )
    printed = _printed(record, monkeypatch)
    assert "at or above the cut-off 0.700" in printed
    row = next(line for line in printed.splitlines() if "Expected Behaviour" in line)
    assert [cell.strip() for cell in row.split("│")[1:-1]] == [
        "invented-case",
        "Expected Behaviour",
        "0",
        "1",
        "1",
        "0.000",
        "0.000",
    ]


@pytest.mark.parametrize(
    ("embedding_model", "applied"),
    [("invented-embedding-model", True), ("another-model", False)],
)
def test_an_embedding_threshold_applies_only_to_a_run_with_its_embedding_model(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    embedding_model: str,
    applied: bool,
) -> None:
    monkeypatch.setattr(
        "metis.testbed.wizard.embeddings.GatewayEmbedder", InventedEmbedder
    )

    record, _ = _run(
        tmp_path, matcher=_matcher(embedding_model=embedding_model), embedded=True
    )

    assert record.cases[0].error is None
    assert (record.matcher is not None) is applied
    assert bool(record.profile_match) is applied
    assert (record.no_profile_match is None) is applied


def test_a_decision_model_is_called_once_per_pairing_and_the_run_keeps_its_answers(
    tmp_path: Path,
) -> None:
    source = InventedSource(
        "gemini-decision-2",
        {
            "Refund status": [0.2],
            "Delivery": [0.8],
            "Reports the status": [0.4],
            "Accurate": [0.6],
        },
    )
    matcher = _matcher(
        "decision.gemini-decision-2",
        prompt="core",
        model="gemini-decision-2",
        cutoff=0.5,
    )

    record, output = _run(tmp_path, matcher=matcher, sources=lambda *_: source)

    assert _matched(record) == {"features": 1, "behaviours": 0, "criteria": 1}
    assert len(source.sent) == 4
    shown_reference = shown_texts(_specification(REFERENCE))
    shown_generated = shown_texts(_specification(GENERATED))
    queue_text = render_item(
        {
            "reference": dict(shown_reference["criteria"]["AC-Correct"]),
            "generated": dict(shown_generated["criteria"]["AC-Accurate"]),
        }
    )
    assert queue_text in source.sent

    scores = record.cases[0].scores
    assert scores is not None
    pairings = run_pairings(
        "invented-case",
        scores,
        _specification(REFERENCE),
        _specification(GENERATED),
    )
    again = decide_pairings(
        matcher,
        pairings,
        embedding_models=set(),
        answers_path=output / MATCHER_ANSWERS,
        env={},
        sources=lambda *_: source,
    )

    assert len(source.sent) == 4
    assert sum(again.values()) == 2


def test_a_judge_decides_each_pairing_by_the_majority_of_its_calls_at_its_effort(
    tmp_path: Path,
) -> None:
    source = InventedSource(
        "bedrock.claude-opus-5-5",
        {
            "Refund status": [True, False, True],
            "Delivery": [False, False, True],
            "Reports the status": [True, True, False],
            "Accurate": [False, True, False],
        },
    )
    matcher = _matcher(
        "judge.claude-opus-5-5",
        model="bedrock.claude-opus-5-5",
        effort="high",
        cutoff=None,
    )
    efforts: list[ReasoningEffort | None] = []

    def judge(method: Method, prompt: Prompt, env: Mapping[str, str]) -> AnswerSource:
        assert isinstance(method.kind, JudgeModel)
        efforts.append(method.kind.effort)
        return source

    record, output = _run(tmp_path, matcher=matcher, sources=judge)

    assert _matched(record) == {"features": 1, "behaviours": 1, "criteria": 0}
    assert len(source.sent) == 12
    assert efforts == ["high"]
    assert "decides that it is" in (output / "report.md").read_text()


def test_a_matcher_without_its_key_reports_no_profile_match_and_says_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    matcher = _matcher(
        "decision.gemini-decision-2", model="gemini-decision-2", cutoff=0.5
    )

    record, output = _run(tmp_path, matcher=matcher, sources=source_for, env={})

    assert record.matcher is None
    assert record.profile_match == {}
    assert record.cases[0].profile_match == {}
    reason = "The matcher cannot call its model: GEMINI_API_KEY is not set."
    assert record.no_profile_match == reason
    assert f"{reason} {NOT_REPORTED}" in (output / "report.md").read_text()
    assert reason in _printed(record, monkeypatch)


def test_a_run_without_a_matcher_reports_no_profile_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record, output = _run(tmp_path, matcher=None)

    assert record.matcher is None
    assert record.profile_match == {}
    assert record.cases[0].profile_match == {}
    report = (output / "report.md").read_text()
    assert f"{NO_MATCHER} {NOT_REPORTED}" in report
    assert "recall |" not in report
    printed = _printed(record, monkeypatch)
    assert NOT_REPORTED in printed
    assert "Recall" not in printed
