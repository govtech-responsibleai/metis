"""The Vendi score (Friedman and Dieng, 2023) of a set of texts.

The caller supplies the embedding of each text, so this package needs no embedding model.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from pydantic import BaseModel

Embeddings = Mapping[str, Sequence[float]]
"""The embedding vector of each text, with the text as the key."""

_MAX_SWEEPS = 100
_CONVERGED = 1e-24


class VendiScore(BaseModel):
    """How many distinct items a set of ``count`` items is worth."""

    count: int
    effective_number: float
    ratio: float
    """``effective_number`` divided by ``count``."""


def node_text(name: str, description: str) -> str:
    """The text that is embedded for a named item of a Specification."""
    return f"{name}\n{description}"


def cosine_similarities(
    texts: Sequence[str], embeddings: Embeddings
) -> list[list[float]]:
    """Return the cosine similarity of each pair of texts, in the order of ``texts``."""
    missing = [text for text in texts if text not in embeddings]
    if missing:
        raise ValueError(
            f"{len(missing)} texts have no embedding. The first is: {missing[0]!r}"
        )
    units = {text: _unit(embeddings[text]) for text in dict.fromkeys(texts)}
    size = len(texts)
    similarities = [[1.0] * size for _ in range(size)]
    for row in range(size):
        for column in range(row + 1, size):
            similarity = sum(
                a * b
                for a, b in zip(units[texts[row]], units[texts[column]], strict=True)
            )
            similarities[row][column] = similarities[column][row] = similarity
    return similarities


def vendi_score(similarities: Sequence[Sequence[float]]) -> VendiScore:
    """Score a symmetric similarity matrix that has 1 on its diagonal.

    The score is the exponential of the Shannon entropy of the eigenvalues of the matrix
    divided by its size.
    """
    count = len(similarities)
    if count == 0:
        raise ValueError("A Vendi score needs at least one item.")
    eigenvalues = _symmetric_eigenvalues(
        [[value / count for value in row] for row in similarities]
    )
    # Rounding can put an eigenvalue of 0 just below 0, and 0 adds nothing to the entropy.
    entropy = -sum(value * math.log(value) for value in eigenvalues if value > 0)
    effective_number = math.exp(entropy)
    return VendiScore(
        count=count, effective_number=effective_number, ratio=effective_number / count
    )


def _unit(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if not math.isfinite(norm) or norm == 0:
        raise ValueError("An embedding needs a finite norm above zero.")
    return [value / norm for value in vector]


def _symmetric_eigenvalues(matrix: list[list[float]]) -> list[float]:
    """Diagonalise a symmetric matrix in place with the cyclic Jacobi method."""
    size = len(matrix)
    for _ in range(_MAX_SWEEPS):
        off_diagonal = sum(
            matrix[row][column] ** 2
            for row in range(size)
            for column in range(row + 1, size)
        )
        if off_diagonal <= _CONVERGED:
            return [matrix[index][index] for index in range(size)]
        for p in range(size - 1):
            for q in range(p + 1, size):
                if matrix[p][q] == 0.0:
                    continue
                theta = (matrix[q][q] - matrix[p][p]) / (2 * matrix[p][q])
                tangent = math.copysign(1.0, theta) / (
                    abs(theta) + math.hypot(theta, 1)
                )
                cosine = 1 / math.hypot(tangent, 1)
                sine = tangent * cosine
                for row in matrix:
                    row[p], row[q] = (
                        cosine * row[p] - sine * row[q],
                        sine * row[p] + cosine * row[q],
                    )
                row_p, row_q = matrix[p], matrix[q]
                matrix[p] = [
                    cosine * a - sine * b for a, b in zip(row_p, row_q, strict=True)
                ]
                matrix[q] = [
                    sine * a + cosine * b for a, b in zip(row_p, row_q, strict=True)
                ]
    raise ArithmeticError("The eigenvalues of the similarity matrix did not converge.")
