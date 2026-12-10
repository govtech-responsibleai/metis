"""Read use cases from the shared input and output folder layout."""

from pathlib import Path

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
