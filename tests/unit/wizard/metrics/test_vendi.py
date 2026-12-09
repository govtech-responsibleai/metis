"""The Vendi score of a similarity matrix, and the similarities from fixed embeddings."""

from __future__ import annotations

import math

import pytest

from metis.wizard.metrics.vendi import cosine_similarities, vendi_score


def _effective_number(eigenvalues: list[float]) -> float:
    return math.exp(-sum(value * math.log(value) for value in eigenvalues if value))


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        ("AAAA", 1.0),
        ("AABB", 2.0),
        ("AAAB", _effective_number([0.75, 0.25])),
        ("ABCD", 4.0),
    ],
)
def test_items_with_similarity_zero_or_one_give_the_known_score(
    items: str, expected: float
) -> None:
    similarities = [[float(a == b) for b in items] for a in items]

    score = vendi_score(similarities)

    assert score.count == 4
    assert score.effective_number == pytest.approx(expected)
    assert score.ratio == pytest.approx(expected / 4)


@pytest.mark.parametrize(
    ("similarities", "eigenvalues"),
    [
        ([[1.0, 0.6], [0.6, 1.0]], [0.8, 0.2]),
        (
            [[1.0, 0.5, 0.0], [0.5, 1.0, 0.5], [0.0, 0.5, 1.0]],
            [(1 + math.sqrt(0.5)) / 3, 1 / 3, (1 - math.sqrt(0.5)) / 3],
        ),
    ],
)
def test_partly_similar_items_give_the_entropy_of_the_eigenvalues(
    similarities: list[list[float]], eigenvalues: list[float]
) -> None:
    score = vendi_score(similarities)

    assert score.effective_number == pytest.approx(_effective_number(eigenvalues))


def test_no_items_have_no_score() -> None:
    with pytest.raises(ValueError, match="at least one item"):
        vendi_score([])


def test_similarity_is_the_cosine_of_the_two_embeddings() -> None:
    embeddings = {"a": [3.0, 0.0], "b": [3.0, 4.0], "c": [0.0, 0.5]}

    similarities = cosine_similarities(["a", "b", "c", "a"], embeddings)

    assert similarities == [
        pytest.approx([1.0, 0.6, 0.0, 1.0]),
        pytest.approx([0.6, 1.0, 0.8, 0.6]),
        pytest.approx([0.0, 0.8, 1.0, 0.0]),
        pytest.approx([1.0, 0.6, 0.0, 1.0]),
    ]


def test_text_without_an_embedding_is_an_error() -> None:
    with pytest.raises(ValueError, match="no embedding"):
        cosine_similarities(["a", "b"], {"a": [1.0, 0.0]})
