"""The commands of the Test Case judge."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from openai import OpenAIError
from rich.progress import Progress
from rich.table import Table

from metis.core.console import console
from metis.testbed.wizard.annotation import labels_path, read_labels, read_queue
from metis.testbed.wizard.embeddings import read_specification, resolve_specification
from metis.testbed.wizard.test_case_judge.agreement import Agreement, compare
from metis.testbed.wizard.test_case_judge.judge import (
    QUESTIONS,
    GatewayJudgeModel,
    judge_path,
    judge_queue,
    read_judge_answers,
    save_judge_answers,
)
from metis.testbed.wizard.test_case_judge.pairs import build_queue, save_queue

DEFAULT_QUEUE = (
    Path(__file__).resolve().parents[5]
    / "wizard/annotations/test-case-judge.queue.json"
)

app = typer.Typer(help="Build the queue of the Test Case judge, run it, and check it.")

QueuePath = Annotated[
    Path, typer.Option("--queue", dir_okay=False, help="The annotation queue.")
]


def _stop(action: str, exc: Exception) -> typer.Exit:
    console.print(f"[red]Cannot {action}:[/red] {exc}")
    return typer.Exit(code=2)


@app.command("queue")
def write_queue(
    specifications: Annotated[
        list[Path],
        typer.Argument(help="Each specification.yaml that gives Test Cases."),
    ],
    queue: QueuePath = DEFAULT_QUEUE,
    size: Annotated[
        int | None,
        typer.Option(help="Number of items. Without it, every claimed pair is used."),
    ] = None,
    bad_share: Annotated[
        float, typer.Option(help="Share of the items that are bad on purpose.")
    ] = 0.3,
    seed: Annotated[int, typer.Option(help="Seed of the sample and the order.")] = 0,
) -> None:
    """Write the pairs that a person labels for the Test Case judge."""
    try:
        built = build_queue(
            {
                str(path): read_specification(resolve_specification(path))
                for path in specifications
            },
            size=size,
            bad_share=bad_share,
            seed=seed,
        )
        save_queue(queue, built)
    except (OSError, ValueError) as exc:
        raise _stop("write the queue", exc) from exc
    kinds = Counter(
        str(item.metadata.get("bad_pair", "claimed")) for item in built.items
    )
    table = Table(title="Pairs in the queue")
    table.add_column("Kind of pair")
    table.add_column("Items", justify="right")
    for kind, count in sorted(kinds.items()):
        table.add_row(kind, str(count))
    table.add_section()
    table.add_row("All", str(len(built.items)))
    console.print(table)
    console.print(f"Saved: {queue}")


@app.command("run")
def run_judge(queue: QueuePath = DEFAULT_QUEUE) -> None:
    """Ask the judge about every item of the queue and save its answers."""
    try:
        output = judge_path(queue)
        items = read_queue(queue)
        model = GatewayJudgeModel()
        with Progress(console=console, transient=True) as progress:
            task = progress.add_task("Test Case judge", total=len(items.items))
            answers = judge_queue(
                items, model, on_answer=lambda _: progress.advance(task)
            )
        save_judge_answers(output, answers)
    except (OSError, OpenAIError, ValueError) as exc:
        raise _stop("run the Test Case judge", exc) from exc
    accepted = sum(answer.accepted for answer in answers)
    console.print(f"The judge accepts {accepted} of {len(answers)} pairs.")
    console.print(f"Saved: {output}")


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
    """Report how the answers of the judge agree with the labels of each person."""
    try:
        comparison = compare(
            read_queue(queue),
            read_labels(labels_path(queue)),
            read_judge_answers(judge_path(queue)),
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
            _row(table, question.text, annotator.questions[question.id])
        table.add_section()
        _row(table, "Accept the pair", annotator.acceptance)
        console.print(table)
    table = Table(title="Bad pairs that the judge catches")
    for heading in ("Kind of bad pair", "Question", "Pairs", "Caught"):
        table.add_column(heading)
    for bad in comparison.bad_pairs:
        table.add_row(bad.kind, bad.question, str(bad.pairs), str(bad.caught))
    console.print(table)
