"""The commands of the Test Case judge."""

from __future__ import annotations

import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from openai import OpenAIError
from rich.progress import Progress
from rich.table import Table

from metis.core.console import console
from metis.core.model_settings import ModelSettingsError, load_env
from metis.testbed.wizard.annotation import labels_path, read_labels, read_queue
from metis.testbed.wizard.embeddings import read_specification, resolve_specification
from metis.testbed.wizard.matching_benchmark import Unavailable
from metis.testbed.wizard.test_case_judge.agreement import Agreement, compare
from metis.testbed.wizard.test_case_judge.benchmark import (
    CACHE,
    RUBRIC,
    annotator_labels,
    benchmark_items,
    collect_answers,
    print_benchmark,
    requests_for,
    run_benchmark,
    source_for,
)
from metis.testbed.wizard.test_case_judge.judge import (
    QUESTIONS,
    GatewayJudgeModel,
    judge_path,
    judge_queue,
    read_judge_answers,
    save_judge_answers,
)
from metis.testbed.wizard.test_case_judge.pairs import (
    build_queue,
    read_bad_pair_marks,
    save_queue,
)
from metis.testbed.wizard.test_case_judge.selection import (
    JUDGE_PATH,
    judge_method,
    select_judge,
    write_selected_judge,
)

if TYPE_CHECKING:
    from metis.testbed.wizard.test_case_judge.judge import JudgeAnswer

_WIZARD_DATA = Path(__file__).resolve().parents[5] / "wizard"
DEFAULT_QUEUE = _WIZARD_DATA / "annotations/test-case-judge.queue.json"
JUDGE_SET = _WIZARD_DATA / "test-case-judge"
"""The Specifications that a model wrote for the queue, some Test Cases bad on purpose."""
JUDGE_SET_MARKS = JUDGE_SET / "bad-pairs.yaml"

app = typer.Typer(
    help="Build the queue of the Test Case judge, compare the judge with the labels, "
    "benchmark the methods that can be the judge, and select the judge."
)

QueuePath = Annotated[
    Path, typer.Option("--queue", dir_okay=False, help="The annotation queue.")
]


def _stop(action: str, exc: Exception) -> typer.Exit:
    console.print(f"[red]Cannot {action}:[/red] {exc}")
    return typer.Exit(code=2)


@app.command("queue")
def write_queue(
    specifications: Annotated[
        list[Path] | None,
        typer.Argument(
            help="Each specification.yaml that gives Test Cases. "
            "Without one, the judge set is used."
        ),
    ] = None,
    bad_pairs: Annotated[
        Path | None,
        typer.Option(
            dir_okay=False,
            help="The file of marks of the given Specifications. "
            "The judge set has its own file.",
        ),
    ] = None,
    queue: QueuePath = DEFAULT_QUEUE,
    size: Annotated[
        int | None,
        typer.Option(help="Number of items. Without it, every claimed pair is used."),
    ] = None,
    bad_share: Annotated[
        float, typer.Option(help="Share of the items that are bad pairs made by code.")
    ] = 0.0,
    seed: Annotated[int, typer.Option(help="Seed of the sample and the order.")] = 0,
) -> None:
    """Write the pairs that a person labels for the Test Case judge."""
    try:
        if specifications:
            named = {str(path): resolve_specification(path) for path in specifications}
        else:
            named = {
                path.relative_to(_WIZARD_DATA).as_posix(): path
                for path in sorted(JUDGE_SET.glob("*/specification.yaml"))
            }
            bad_pairs = bad_pairs or JUDGE_SET_MARKS
        built = build_queue(
            {name: read_specification(path) for name, path in named.items()},
            marks=read_bad_pair_marks(bad_pairs) if bad_pairs else (),
            size=size,
            bad_share=bad_share,
            seed=seed,
        )
        save_queue(queue, built)
    except (OSError, ValueError) as exc:
        raise _stop("write the queue", exc) from exc
    kinds = Counter(
        (
            str(item.metadata.get("bad_pair", "claimed")),
            str(item.metadata.get("bad_question", "")),
        )
        for item in built.items
    )
    table = Table(title="Pairs in the queue")
    table.add_column("Kind of pair")
    table.add_column("Question of a bad pair")
    table.add_column("Items", justify="right")
    for (kind, question), count in sorted(kinds.items()):
        table.add_row(kind, question, str(count))
    table.add_section()
    table.add_row("All", "", str(len(built.items)))
    console.print(table)
    console.print(f"Saved: {queue}")


def _collect_answers(queue: Path) -> list[JudgeAnswer]:
    """Ask the judge about each item that has no saved answer, and save the answers."""
    output = judge_path(queue)
    items = read_queue(queue)
    saved = read_judge_answers(output) if output.exists() else []
    answered = {answer.item_id for answer in saved}
    missing = [item for item in items.items if item.id not in answered]
    if not missing:
        return saved
    model = GatewayJudgeModel()
    with Progress(console=console, transient=True) as progress:
        task = progress.add_task("Test Case judge", total=len(missing))
        new = judge_queue(
            items.model_copy(update={"items": missing}),
            model,
            on_answer=lambda _: progress.advance(task),
        )
    answers = saved + new
    save_judge_answers(output, answers)
    console.print(f"The judge answered {len(new)} pairs.")
    console.print(f"Saved: {output}")
    return answers


def _share(value: float | None) -> str:
    return f"{value:.3f}" if value is not None else "not defined"


def _row(table: Table, name: str, agreement: Agreement) -> None:
    table.add_row(
        name,
        str(agreement.items),
        _share(agreement.agreement),
        _share(agreement.kappa),
        str(agreement.both_yes),
        str(agreement.person_yes_judge_no),
        str(agreement.person_no_judge_yes),
        str(agreement.both_no),
    )


@app.command("compare")
def compare_with_labels(queue: QueuePath = DEFAULT_QUEUE) -> None:
    """Get the answers of the judge, and report how they agree with each person.

    The judge answers only the items that have no saved answer.
    """
    try:
        answers = _collect_answers(queue)
    except (OSError, OpenAIError, ValueError) as exc:
        raise _stop("run the Test Case judge", exc) from exc
    try:
        comparison = compare(
            read_queue(queue), read_labels(labels_path(queue)), answers
        )
    except (OSError, ValueError) as exc:
        raise _stop("compare the judge with the labels", exc) from exc
    if not comparison.annotators:
        console.print("No item has both a label and an answer of the judge.")
    for annotator in comparison.annotators:
        table = Table(title=f"Test Case judge and {annotator.annotator}")
        for heading in (
            "Decision",
            "Items",
            "Agreement",
            "Cohen's kappa",
            "Both yes",
            "Person yes, judge no",
            "Person no, judge yes",
            "Both no",
        ):
            table.add_column(
                heading, justify="left" if heading == "Decision" else "right"
            )
        for question in QUESTIONS:
            _row(table, question.name, annotator.questions[question.id])
        table.add_section()
        _row(table, "Accept the pair", annotator.acceptance)
        console.print(table)
    table = Table(title="Bad pairs that the judge and each person catch")
    for heading in ("Kind of bad pair", "Question", "Answered by", "Pairs", "Caught"):
        table.add_column(heading)
    for bad in comparison.bad_pairs:
        table.add_row(
            bad.kind, bad.question, bad.answered_by, str(bad.pairs), str(bad.caught)
        )
    console.print(table)


@app.command("benchmark")
def benchmark_command(
    queue: QueuePath = DEFAULT_QUEUE,
    cache: Annotated[
        Path,
        typer.Option(file_okay=False, help="Folder of the saved model answers."),
    ] = CACHE,
) -> None:
    """Report how each method agrees with each person, by question and to accept a pair.

    A model answers only the requests that have no saved answer.
    """
    try:
        load_env()
        benchmark = run_benchmark(queue, cache, env=os.environ)
    except (OSError, ValueError, ModelSettingsError) as exc:
        raise _stop("run the benchmark of the Test Case judge", exc) from exc
    print_benchmark(benchmark)
    if any(
        result.not_scored
        for results in benchmark.results.values()
        for result in results
    ):
        raise typer.Exit(code=1)


@app.command("select")
def select_command(
    method: Annotated[
        str, typer.Option(help="Id of an LLM judge of the Test Case judge benchmark.")
    ],
    annotator: Annotated[
        str, typer.Option(help="Name of the annotator whose labels select the judge.")
    ],
    prompt: Annotated[str, typer.Option(help="Id of a prompt of the judge.")] = RUBRIC,
    calls: Annotated[
        int,
        typer.Option(
            help="Calls of the judge for each pair in a run. The agreement is "
            "scored on the first calls of the benchmark."
        ),
    ] = 1,
    queue: QueuePath = DEFAULT_QUEUE,
    cache: Annotated[
        Path,
        typer.Option(file_okay=False, help="Folder of the saved model answers."),
    ] = CACHE,
    output: Annotated[
        Path, typer.Option(dir_okay=False, help="File of the Test Case judge.")
    ] = JUDGE_PATH,
) -> None:
    """Select the Test Case judge that decides Groundedness, and save it for later runs.

    The judge answers only the pairs that have no saved answer in the benchmark.
    """
    try:
        load_env()
        chosen = judge_method(method, prompt)
        read = read_queue(queue)
        labels = annotator_labels(read, read_labels(labels_path(queue))).get(
            annotator, {}
        )
        answers = collect_answers(
            chosen,
            requests_for(
                chosen, prompt, benchmark_items(read, {annotator: labels}), labels
            ),
            cache,
            source_for(chosen, os.environ),
        )
        if answers.failures:
            raise ValueError(
                f"The judge has no answer for {len(answers.failures)} pairs. "
                f"The first failure: {answers.failures[0][:240]}"
            )
        judge = select_judge(
            method,
            prompt,
            read,
            annotator,
            labels,
            answers,
            calls=calls,
            queue_name=queue.name,
            now=datetime.now(UTC),
        )
    except (OSError, ValueError, Unavailable, ModelSettingsError) as exc:
        raise _stop("select the Test Case judge", exc) from exc
    write_selected_judge(output, judge)
    kappa = "not defined" if judge.kappa is None else f"{judge.kappa:.3f}"
    console.print(
        f"Test Case judge {judge.method} with the prompt {judge.prompt}, at the "
        f"effort {judge.effort or 'of its vendor'}, with {judge.calls} "
        f"{'call' if judge.calls == 1 else 'calls'} for "
        f"each pair. Held-out agreement to accept a "
        f"pair on {judge.labelled_pairs} labelled pairs: {judge.agreement:.1%}. "
        f"Cohen's kappa: {kappa}.",
        markup=False,
    )
    console.print(f"Saved: {output}")
