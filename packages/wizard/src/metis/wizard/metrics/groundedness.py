"""Groundedness: the share of Test Cases that the Test Case judge accepts.

The caller supplies the verdicts of the judge. This module makes no model call.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

if TYPE_CHECKING:
    from collections.abc import Mapping

    from metis.core.specification import Specification

TestCaseLink = tuple[str, str]
"""The id of a Test Case and the id of one Expected Behaviour that it points to."""


class Groundedness(BaseModel):
    """The ids of the Test Cases that the judge accepts, and of those that it rejects."""

    accepted: list[str]
    rejected: list[str]

    @property
    def value(self) -> float | None:
        """The share of accepted Test Cases, or `None` without a Test Case."""
        total = len(self.accepted) + len(self.rejected)
        return len(self.accepted) / total if total else None


def groundedness(
    specification: Specification, verdicts: Mapping[TestCaseLink, bool]
) -> Groundedness:
    """Compute Groundedness from one verdict for each link of each Test Case.

    A verdict is `True` when the judge accepts the pair of the Test Case and the
    Expected Behaviour. The judge accepts a Test Case when it accepts every pair of
    that Test Case. A Test Case that points to no Expected Behaviour is rejected.
    """
    result = Groundedness(accepted=[], rejected=[])
    for task in specification.tasks:
        links = [(task.id, behaviour_id) for behaviour_id in task.behaviour_refs]
        missing = [link for link in links if link not in verdicts]
        if missing:
            raise ValueError(f"The judge gave no verdict for the links {missing}.")
        grounded = bool(links) and all(verdicts[link] for link in links)
        (result.accepted if grounded else result.rejected).append(task.id)
    return result
