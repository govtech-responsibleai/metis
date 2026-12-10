"""Read use cases from the shared input and output folder layout."""

from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from metis.testbed.wizard.contracts import CaseConfig

FULL_INPUT_FOLDER = "inputs/full"
SHORTENED_INPUT_FOLDER = "inputs/short"
REFERENCE_FILE = "outputs/reference/specification.yaml"
# In the shortened input folder, but not a part of the initial input. Wizard never gets it.
IMPLICIT_REQUIREMENTS_NAME = "implicit-requirements.yaml"


def load_case(
    evals_root: Path, relative: str, *, input_folder: str = FULL_INPUT_FOLDER
) -> tuple[CaseConfig, Path]:
    """Find the prompt and supporting documents without exposing the reference.

    ``input_folder`` selects the initial input of the case: the full one or the shortened one.
    """
    root = (evals_root / relative).resolve()
    if not root.is_relative_to(evals_root.resolve()) or root == evals_root.resolve():
        raise ValueError(f"Use case is outside the evaluation folder: {relative}")
    if not root.is_dir():
        raise FileNotFoundError(root)
    inputs = []
    for path in sorted((root / input_folder).rglob("*")):
        if (
            not path.is_file()
            or path == root / input_folder / IMPLICIT_REQUIREMENTS_NAME
            or any(part.startswith(".") for part in path.relative_to(root).parts)
        ):
            continue
        if not path.resolve().is_relative_to((root / input_folder).resolve()):
            raise ValueError(f"Input is outside the input folder: {path}")
        inputs.append(path.relative_to(root).as_posix())
    return CaseConfig(
        id=root.name,
        component="wizard",
        inputs=inputs,
        expected_output=REFERENCE_FILE,
    ), root


class ImplicitRequirement(BaseModel):
    """One requirement of a case that the shortened initial input does not state."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    text: str = Field(min_length=1)


class ImplicitRequirementsFile(BaseModel):
    """The contents of `implicit-requirements.yaml`."""

    model_config = ConfigDict(extra="forbid")

    implicit_requirements: list[ImplicitRequirement] = Field(min_length=1)

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        ids = [requirement.id for requirement in self.implicit_requirements]
        repeated = sorted({item for item in ids if ids.count(item) > 1})
        if repeated:
            raise ValueError(
                f"Implicit requirement ids are used more than once: {', '.join(repeated)}"
            )
        return self


def load_implicit_requirements(path: Path) -> list[ImplicitRequirement]:
    """Read the implicit requirements of one case, in the order of the file."""
    data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    return ImplicitRequirementsFile.model_validate(data).implicit_requirements
