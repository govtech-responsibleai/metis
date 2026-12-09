"""Invented data for the tests of the testbed."""

from __future__ import annotations

from pathlib import Path

from metis.core.specification import Specification
from metis.testbed.wizard.embeddings import read_specification

LIBRARY_DESK = Path(__file__).parent / "library_desk_specification.yaml"


def library_desk() -> Specification:
    """Three Test Cases. One points to two Expected Behaviours, and one has a fixture."""
    return read_specification(LIBRARY_DESK)
