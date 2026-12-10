"""Small semantic enums shared by the document and conversation contracts."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from metis.core.experiment import PersonaScenarioType


class InteractionType(StrEnum):
    """How text was authored or how the wizard exchanges a response."""

    CHAT = "chat"
    CHOICE = "choice"
    FORM = "form"


# The types that the Wizard writes and offers. `ADVERSARIAL` joins them when the Wizard starts
# to use it.
WrittenType = Literal[PersonaScenarioType.TYPICAL, PersonaScenarioType.EDGE]

# The share of each written type in a drafted set of Personas or Scenarios, in percent.
STARTING_SPLIT: dict[WrittenType, int] = {
    PersonaScenarioType.TYPICAL: 80,
    PersonaScenarioType.EDGE: 20,
}
