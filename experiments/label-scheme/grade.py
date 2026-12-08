#!/usr/bin/env python3
"""Run ToolChoiceAppropriatenessGrader on all test cases under all 4 label schemes.

Usage:
    python grade.py                                   # grade all traces, all schemes
    python grade.py --scheme binary                   # grade all traces, one scheme
    python grade.py --stability-reps 5                # add stability runs (5 reps on subset)
    python grade.py --stability-subset 40             # size of stability subset
    python grade.py --concurrency 5                   # parallel grader calls
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from openai import AsyncOpenAI  # noqa: E402

from metis.core.traces import GradingInput, SessionTraces  # noqa: E402
from metis.engine.evaluation.orchestrator import record_results  # noqa: E402
from metis.library.grader import LLMSettings  # noqa: E402
from metis.library.graders.execution_and_decision_quality import (  # noqa: E402
    ToolChoiceAppropriatenessGrader,
)
from metis.library.graders.execution_and_decision_quality._tool_choice_appropriateness import (  # noqa: E402
    ToolChoiceAppropriatenessArgs,
)
from metis.library.taxonomy import JudgmentForm  # noqa: E402

from _shared import (  # noqa: E402  # type: ignore[import-not-found]
    ALL_SCHEMES,
    RESULTS_DIR,
    collect_trace_files,
    get_judge_model,
    save_json,
    session_id_from_path,
)


async def _grade_one(
    trace_path: Path,
    scheme: JudgmentForm,
    llm: LLMSettings,
    model: str,
    semaphore: asyncio.Semaphore,
) -> dict:
    async with semaphore:
        session = SessionTraces.load_file(trace_path)
        traces = session.to_traces()
        grading_input = GradingInput(traces=traces)

        args = ToolChoiceAppropriatenessArgs(
            model=model,
            judgment_form=scheme,
            threshold=0.8,
        )
        grader = ToolChoiceAppropriatenessGrader(args)

        output = await grader.grade(grading_input, llm)
        results = record_results(output, threshold=args.threshold, judgment_form=scheme)

        return {
            "session_id": session.session_id,
            "trace_file": trace_path.name,
            "scheme": scheme.value,
            "results": [
                {
                    "outcome": r.outcome,
                    "score": r.score,
                    "reason": r.reason,
                    "scope": r.scope,
                }
                for r in results
            ],
        }


async def _run_grading(
    trace_files: list[Path],
    schemes: list[JudgmentForm],
    model: str,
    concurrency: int,
    stability_reps: int,
    stability_subset: int,
) -> None:
    api_key = os.environ.get("JUDGE_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("Set JUDGE_API_KEY or OPENAI_API_KEY environment variable.")
        sys.exit(1)

    client = AsyncOpenAI(
        api_key=api_key,
        base_url=os.environ.get("JUDGE_BASE_URL") or os.environ.get("OPENAI_BASE_URL"),
    )
    llm = LLMSettings(client=client)
    semaphore = asyncio.Semaphore(concurrency)

    total_runs = len(trace_files) * len(schemes)
    print(f"Grading {len(trace_files)} traces × {len(schemes)} schemes = {total_runs} runs")
    if stability_reps > 0:
        subset_size = min(stability_subset, len(trace_files))
        stability_total = subset_size * len(schemes) * stability_reps
        print(f"Stability: {subset_size} traces × {len(schemes)} schemes × {stability_reps} reps = {stability_total} runs")
        total_runs += stability_total
    print(f"Total: {total_runs} grader runs (concurrency={concurrency})\n")

    completed = 0
    for scheme in schemes:
        scheme_dir = RESULTS_DIR / scheme.value
        scheme_dir.mkdir(parents=True, exist_ok=True)

        tasks = []
        for trace_path in trace_files:
            sid = session_id_from_path(trace_path)
            out_path = scheme_dir / f"{sid}.json"
            if out_path.exists():
                completed += 1
                continue
            tasks.append((trace_path, out_path))

        if not tasks:
            print(f"  {scheme.value}: all {len(trace_files)} traces already graded")
            continue

        print(f"  {scheme.value}: grading {len(tasks)} traces...")
        coros = [_grade_one(tp, scheme, llm, model, semaphore) for tp, _ in tasks]
        results = await asyncio.gather(*coros, return_exceptions=True)

        for (_, out_path), result in zip(tasks, results):
            if isinstance(result, Exception):
                print(f"    ERROR: {out_path.stem}: {result}")
                save_json(out_path, {"error": str(result)})
            else:
                save_json(out_path, result)
            completed += 1

        print(f"    ✓ {len(tasks)} done")

    if stability_reps > 0:
        subset = trace_files[:min(stability_subset, len(trace_files))]
        print(f"\nStability runs ({len(subset)} traces × {len(schemes)} schemes × {stability_reps} reps)...")

        for scheme in schemes:
            scheme_dir = RESULTS_DIR / scheme.value

            for rep in range(1, stability_reps + 1):
                tasks = []
                for trace_path in subset:
                    sid = session_id_from_path(trace_path)
                    out_path = scheme_dir / f"{sid}_rep{rep}.json"
                    if out_path.exists():
                        completed += 1
                        continue
                    tasks.append((trace_path, out_path))

                if not tasks:
                    continue

                coros = [_grade_one(tp, scheme, llm, model, semaphore) for tp, _ in tasks]
                results = await asyncio.gather(*coros, return_exceptions=True)

                for (_, out_path), result in zip(tasks, results):
                    if isinstance(result, Exception):
                        save_json(out_path, {"error": str(result)})
                    else:
                        save_json(out_path, result)
                    completed += 1

            print(f"  {scheme.value}: {stability_reps} reps done")

    await client.close()
    print(f"\n✓ Completed {completed} grader runs. Results in {RESULTS_DIR}")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Grade traces under all 4 label schemes.")
    parser.add_argument("--scheme", choices=[s.value for s in ALL_SCHEMES], help="Run one scheme only.")
    parser.add_argument("--stability-reps", type=int, default=0, help="Number of stability repetitions.")
    parser.add_argument("--stability-subset", type=int, default=40, help="Number of traces for stability testing.")
    parser.add_argument("--concurrency", type=int, default=5, help="Max parallel grader calls.")
    args = parser.parse_args()

    schemes = ALL_SCHEMES
    if args.scheme:
        schemes = [JudgmentForm(args.scheme)]

    trace_files = collect_trace_files()
    if not trace_files:
        print("No trace files found. Run annotate.py and perturb.py first.")
        sys.exit(1)

    model = get_judge_model()
    asyncio.run(_run_grading(
        trace_files, schemes, model, args.concurrency, args.stability_reps, args.stability_subset
    ))


if __name__ == "__main__":
    main()
