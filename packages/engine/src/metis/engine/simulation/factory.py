"""RunnerFactory protocol — the lifecycle every runner factory shares."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pathlib import Path

    from metis.engine.simulation.runner import Runner


class RunnerFactory(Protocol):
    """Factory that manages shared resources and creates Runner instances.

    Implementations own the lifecycle of expensive shared state (e.g., a
    browser process) and produce fresh Runner instances per attempt.

    A factory may define a classmethod ``from_specification(specification, specification_dir)``.
    ``metis engine simulate`` then builds it with the specification and the experiment's
    ``specification/`` folder instead of with no arguments. It is optional, so it is not declared
    here.

    ``create`` returns a :class:`metis.engine.simulation.runner.Runner`. The runner is imported
    for type checking only, so this module does not import it at runtime.
    """

    async def start(self) -> None:
        """Acquire shared resources (launch browser, open connection pool)."""
        ...

    async def create(
        self, run_dir: Path, fixtures_dir: Path, experiment_root: Path
    ) -> Runner:
        """Create a fresh Runner for one attempt."""
        ...

    async def close(self) -> None:
        """Release shared resources."""
        ...
