"""Compute the Specification quality of a saved run again.

The command reads the generated Specification of each scored case and the reference
that its saved scores name. It computes every score again with the saved embeddings
and the saved answers of the Test Case judge, so only a missing text or a pair that
the judge did not see makes a call. The result goes to `specification-quality.json`
in the folder of the run, and `run.json` stays as the run saved it.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from metis.core.console import console
from metis.core.model_settings import ModelSettingsError, load_env
from metis.testbed.wizard.calculation import RESULTS_ROOT, FolderScores
from metis.testbed.wizard.contracts import (
    CaseQuality,
    EvaluationRecord,
    SavedRunQuality,
)
from metis.testbed.wizard.embeddings import ensure_embeddings, save_cache
from metis.testbed.wizard.specification_quality import (
    cache_vectors,
    print_specification_quality,
    specification_quality,
)
from metis.testbed.wizard.test_case_judge.selection import (
    JUDGE_PATH,
    read_selected_judge,
)
from metis.testbed.wizard.test_case_judge.verdicts import (
    JUDGE_ANSWERS,
    judge_qualities,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from metis.core.specification import Specification
    from metis.testbed.wizard.contracts import (
        SelectedTestCaseJudge,
        SpecificationQuality,
    )
    from metis.testbed.wizard.embeddings import TextEmbedder
    from metis.testbed.wizard.test_case_judge.benchmark import AnswerSource, Method

QUALITY_FILE = "specification-quality.json"


def compute_saved_quality(
    run_dir: Path,
    *,
    judge: SelectedTestCaseJudge | None,
    cache_dir: Path,
    env: Mapping[str, str],
    now: datetime,
    embedder: TextEmbedder | None = None,
    sources: Callable[[Method, Mapping[str, str]], AnswerSource] | None = None,
) -> tuple[SavedRunQuality, list[str]]:
    """Compute the Specification quality of each scored case of a saved run.

    A case is scored when the run saved its scores, which name its reference. The second value says why each
    other case is left out.
    """
    record = EvaluationRecord.model_validate_json(
        (run_dir / "run.json").read_text(encoding="utf-8")
    )
    pending: dict[str, tuple[Specification, SpecificationQuality]] = {}
    case_ids: list[str] = []
    left_out: list[str] = []
    for result in record.cases:
        if result.score_report is None or result.generated_specification is None:
            left_out.append(f"{result.case_id} has no saved scores.")
            continue
        scores_path = (run_dir / result.score_report).with_suffix(".json")
        saved = FolderScores.model_validate_json(
            scores_path.read_text(encoding="utf-8")
        )
        if saved.reference is None:
            left_out.append(f"{result.case_id} has no reference.")
            continue
        for name, path in (
            ("generated", run_dir / result.generated_specification),
            ("reference", Path(saved.reference)),
        ):
            embedded = ensure_embeddings(path, embedder=embedder)
            pending[f"{result.case_id} {name}"] = (
                embedded.specification,
                specification_quality(
                    embedded.specification, cache_vectors(embedded.cache)
                ),
            )
        case_ids.append(result.case_id)
    qualities = (
        {name: quality for name, (_, quality) in pending.items()}
        if judge is None
        else judge_qualities(pending, judge, cache_dir, env, sources)
    )
    saved_quality = SavedRunQuality(
        run=record.id,
        computed_at=now,
        test_case_judge=judge,
        cases=[
            CaseQuality(
                case_id=case_id,
                quality=qualities[f"{case_id} generated"],
                reference_quality=qualities[f"{case_id} reference"],
            )
            for case_id in case_ids
        ],
    )
    save_cache(run_dir / QUALITY_FILE, saved_quality)
    return saved_quality, left_out


def _score(value: float | None) -> str:
    return "not computed" if value is None else f"{value:.3f}"


def quality_command(
    run: Annotated[
        Path,
        typer.Argument(
            exists=True, file_okay=False, help="Folder of a saved run with run.json."
        ),
    ],
    judge: Annotated[
        Path,
        typer.Option(
            "--test-case-judge",
            dir_okay=False,
            help="File of the Test Case judge that decides Groundedness and "
            "Validated Coverage. Neither is computed when it does not exist.",
        ),
    ] = JUDGE_PATH,
    results: Annotated[
        Path,
        typer.Option(
            file_okay=False,
            help="Results root, which keeps the saved answers of the judge.",
        ),
    ] = RESULTS_ROOT,
) -> None:
    """Compute the Specification quality of a saved run again."""
    try:
        load_env()
        selected = read_selected_judge(judge)
        saved, left_out = compute_saved_quality(
            run,
            judge=selected,
            cache_dir=results / JUDGE_ANSWERS,
            env=os.environ,
            now=datetime.now(UTC),
        )
    except (FileNotFoundError, ModelSettingsError, ValueError) as exc:
        console.print(f"[red]Cannot compute the Specification quality:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    print_specification_quality(saved.cases, _score)
    for reason in left_out:
        console.print(f"Left out: {reason}", markup=False)
    console.print(f"Saved: {run / QUALITY_FILE}", markup=False)


__all__ = ["QUALITY_FILE", "compute_saved_quality", "quality_command"]
