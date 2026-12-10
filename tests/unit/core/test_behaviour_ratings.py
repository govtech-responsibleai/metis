"""The importance and complexity ratings that a Specification records for a Behaviour."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from metis.core.profile import BehaviourRatings, Rating
from metis.core.specification import Specification


def _document(**behaviour: Any) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "id": "exp",
        "target": {"name": "T", "users": "U", "description": "D"},
        "features": [
            {
                "id": "F-1",
                "name": "F",
                "description": "D",
                "behaviours": [
                    {"id": "EB-1", "name": "B", "description": "D", **behaviour}
                ],
            }
        ],
    }


def _behaviour(document: dict[str, Any]) -> dict[str, Any]:
    return document["features"][0]["behaviours"][0]


def test_ratings_round_trip() -> None:
    spec = Specification.model_validate(
        _document(ratings={"importance": "high", "complexity": "low"})
    )

    assert spec.features[0].behaviours[0].ratings == BehaviourRatings(
        importance=Rating.HIGH, complexity=Rating.LOW
    )
    dumped = spec.model_dump(mode="json")
    assert _behaviour(dumped)["ratings"] == {"importance": "high", "complexity": "low"}
    assert Specification.model_validate(dumped) == spec


def test_a_behaviour_without_ratings_loads_and_writes_no_ratings_key() -> None:
    spec = Specification.model_validate(_document())

    assert spec.features[0].behaviours[0].ratings is None
    assert "ratings" not in _behaviour(spec.model_dump(mode="json"))


@pytest.mark.parametrize(
    "ratings",
    [
        {"importance": "high"},
        {"importance": "high", "complexity": "extreme"},
        {"importance": "high", "complexity": "low", "risk": "low"},
    ],
)
def test_incomplete_or_unknown_ratings_are_rejected(ratings: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Specification.model_validate(_document(ratings=ratings))
