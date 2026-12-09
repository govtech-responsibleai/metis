"""Check the similarity threshold, its annotation queue, and the Profile match."""

from __future__ import annotations

from metis.core.profile import Behaviour, Criterion, Feature, Target
from metis.core.specification import Specification
from metis.testbed.wizard.contracts import ProfileMatch
from metis.testbed.wizard.scoring import (
    compare_specifications,
    pooled_profile_match,
    profile_match,
)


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
    assert profile_match(features, 0.7) == ProfileMatch(
        matched=1, reference_count=2, generated_count=2, recall=0.5, precision=0.5
    )
    assert profile_match(features, 0.71).matched == 0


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
    assert profile_match(behaviours, 0.8) == ProfileMatch(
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

    assert profile_match(criteria, 0.6) == ProfileMatch(
        matched=1, reference_count=2, generated_count=1, recall=0.5, precision=1.0
    )


def test_a_reference_item_that_is_split_in_two_matches_one_generated_item() -> None:
    reference = _specification({"Refunds": {}})
    generated = _specification({"Refund status": {}, "Refund amount": {}})
    similarity = FixedSimilarity(
        {("Refunds", "Refund status"): 0.8, ("Refunds", "Refund amount"): 0.7}
    )

    features = compare_specifications(generated, reference, similarity).features

    assert profile_match(features, 0.6) == ProfileMatch(
        matched=1, reference_count=1, generated_count=2, recall=1.0, precision=0.5
    )
    assert profile_match(features, 0.9).recall == 0.0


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

    assert profile_match(features, 0.5) == ProfileMatch(
        matched=0, reference_count=0, generated_count=0, recall=None, precision=None
    )
