"""A Vendi score on the Expected Behaviours, with the pairs that are most alike.

This result is about the Profile. It is separate from Distinctness, which is about the
Test Cases.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

from metis.wizard.metrics.vendi import (
    Embeddings,
    VendiScore,
    cosine_similarities,
    node_text,
    vendi_score,
)

if TYPE_CHECKING:
    from metis.core.specification import Specification


class BehaviourVendiPair(BaseModel):
    """Two Expected Behaviours and the cosine similarity of their texts."""

    first_id: str
    second_id: str
    similarity: float


class BehaviourVendi(BaseModel):
    score: VendiScore
    most_similar_pairs: list[BehaviourVendiPair]
    """The pairs to show as a near-duplicate warning, with the most similar pair first."""


def behaviour_texts(specification: Specification) -> list[str]:
    """Return the embedded text of each Expected Behaviour, in document order."""
    return [
        node_text(behaviour.name, behaviour.description)
        for behaviour in specification.behaviours()
    ]


def behaviour_vendi(
    specification: Specification, embeddings: Embeddings, *, pairs: int = 5
) -> BehaviourVendi:
    """Score every Expected Behaviour, measured or not, and list at most ``pairs`` pairs."""
    ids = [behaviour.id for behaviour in specification.behaviours()]
    similarities = cosine_similarities(behaviour_texts(specification), embeddings)
    ranked = sorted(
        (
            BehaviourVendiPair(
                first_id=ids[row],
                second_id=ids[column],
                similarity=similarities[row][column],
            )
            for row in range(len(ids))
            for column in range(row + 1, len(ids))
        ),
        key=lambda pair: pair.similarity,
        reverse=True,
    )
    return BehaviourVendi(
        score=vendi_score(similarities), most_similar_pairs=ranked[:pairs]
    )
