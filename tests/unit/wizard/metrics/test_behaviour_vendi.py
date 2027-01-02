"""The Vendi score on the Expected Behaviours, from fixed embeddings."""

from __future__ import annotations

import math

import pytest

from metis.core.profile import Behaviour, Feature, Target
from metis.core.specification import Specification
from metis.wizard.metrics.behaviour_vendi import behaviour_texts, behaviour_vendi


def _specification() -> Specification:
    return Specification(
        target=Target(name="Helpdesk", users="Staff", description="Answers questions."),
        features=[
            Feature(
                id="F-1",
                name="Answers",
                description="Answer questions.",
                behaviours=[
                    Behaviour(
                        id="EB-1", name="Cites", description="Cites.", measured=True
                    ),
                    Behaviour(id="EB-2", name="Quotes", description="Quotes."),
                ],
            ),
            Feature(
                id="F-2",
                name="Refusals",
                description="Refuse unsafe requests.",
                behaviours=[
                    Behaviour(
                        id="EB-3", name="Refuses", description="Refuses.", measured=True
                    )
                ],
            ),
        ],
    )


def _embeddings(specification: Specification) -> dict[str, list[float]]:
    """The similarity of EB-1 is 0.6 with EB-2 and 0 with EB-3. EB-2 and EB-3 have 0.48."""
    vectors = [[1.0, 0.0, 0.0], [0.6, 0.8, 0.0], [0.0, 0.6, 0.8]]
    return dict(zip(behaviour_texts(specification), vectors, strict=True))


def test_score_covers_every_expected_behaviour() -> None:
    specification = _specification()

    result = behaviour_vendi(specification, _embeddings(specification))

    spread = math.hypot(0.6, 0.48)
    eigenvalues = [(1 + spread) / 3, 1 / 3, (1 - spread) / 3]
    expected = math.exp(-sum(value * math.log(value) for value in eigenvalues))
    assert result.score.count == 3
    assert result.score.effective_number == pytest.approx(expected)
    assert result.score.ratio == pytest.approx(expected / 3)


def test_most_similar_pairs_come_first_up_to_the_limit() -> None:
    specification = _specification()

    result = behaviour_vendi(specification, _embeddings(specification), pairs=2)

    assert [(pair.first_id, pair.second_id) for pair in result.most_similar_pairs] == [
        ("EB-1", "EB-2"),
        ("EB-2", "EB-3"),
    ]
    assert [pair.similarity for pair in result.most_similar_pairs] == pytest.approx(
        [0.6, 0.48]
    )


def test_embedded_text_is_the_name_and_the_description() -> None:
    assert behaviour_texts(_specification()) == [
        "Cites\nCites.",
        "Quotes\nQuotes.",
        "Refuses\nRefuses.",
    ]


def test_a_duplicate_expected_behaviour_is_the_most_similar_pair() -> None:
    specification = _specification()
    seeded = specification.model_copy(deep=True)
    copy = seeded.features[1].behaviours[0].model_copy(update={"id": "EB-4"})
    seeded.features[1].behaviours.append(copy)
    embeddings = _embeddings(specification)

    before = behaviour_vendi(specification, embeddings)
    after = behaviour_vendi(seeded, embeddings)

    first = after.most_similar_pairs[0]
    assert (first.first_id, first.second_id) == ("EB-3", "EB-4")
    assert first.similarity == pytest.approx(1.0)
    assert after.score.ratio < before.score.ratio
