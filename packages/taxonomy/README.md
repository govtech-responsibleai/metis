# METIS Taxonomy

Source data and development workbench for the multi-dimensional taxonomy of agentic AI
evaluation constructs. The taxonomy classifies **what** is evaluated about an AI agent,
**how** it is graded, **under what conditions**, **how evaluation is arranged**, and
**how judgment is produced**.

The runtime representation lives in
`packages/library/src/metis/library/taxonomy.py` as Python enums. This package holds
the authoritative CSV versions, the criteria-comparison workbench, and the validation
experiment archives.

## Taxonomy Structure

Current working draft: `taxonomy/taxonomy_v8.csv`, with five dimensions, 30
sub-dimensions, and 175 attributes. Earlier versions and frozen experiment inputs are
retained.

| Dimension | Question | Sub-dimensions | Attributes |
|-----------|----------|---------------|------------|
| Measure | What quality is judged? | Task and Output Quality; Execution and Decision Quality; Resource Use; Reliability and Robustness; Safety; Security; Interaction Quality | 82 |
| Scope | What is the unit of evidence? | Atomic; Interaction | 10 |
| Context | Under what conditions? | Domain; Environment; Interaction; Observability; Task Horizon; Determinism; Threat Conditions; Tool Availability | 19 |
| Configuration | How is evaluation arranged? | Lifecycle Stage; Environment Realization; Evidence Acquisition; Operational Exposure; Evaluation Timing; Evaluation Purpose; Case Design; Runs per Case; Evaluation Validity | 32 |
| Mechanism | How is judgment produced? | Judge Type; Reference; Judgment Form; Aggregation | 32 |

## Criteria version comparison

Run `make comparison` and open `reports/criteria_comparison.html`. Compare version
scorecards, the requirement-by-version coverage matrix, definition evidence, lineage
and criterion similarities. Run `make semantic-map` after installing embedding
dependencies to generate local 384-dimensional embeddings and weak-match rankings.

See [the workbench guide](docs/criteria_workbench.md) for review import, provenance,
held-out evidence, paired uncertainty, the regression gate and optional embedding maps.

## Package Layout

```
taxonomy/                   Taxonomy CSV versions (v2–v8) and changelog
  other sources/            Reference taxonomies, framework tests, and human scenarios
data/                       Processed data, normalized tests, benchmark cases
  assessments/              Original human-assessor JSON exports
  benchmark_cases_revised.csv  34 cases from 9 benchmarks
  evaluation_evidence_revised.csv  Provenance and evaluator details per case
  split_groups.csv          Dev/holdout assignments with group rationale
  criteria_workbench/       Workbench state (corpus, registry, reviews)
schemas/                    JSON schemas for classification output
src/                        Pipeline source code
  criteria_workbench/       Criteria-comparison workbench (HTML + Python)
  taxonomy_converter.py     CSV to YAML conversion
  taxonomy_validator.py     Schema validation
  metrics.py                Coverage metrics
prompts/                    Classification prompt templates
benchmarks/                 Benchmark registry
experiments/
  panel_01/                 Three-judge classification experiment (stripped)
  panel_02/                 Collaborative classification experiment (stripped)
docs/                       Workbench guide + research references
tests/                      Workbench and pipeline tests
```

## Pipeline

```
make comparison   # Build criteria-comparison workbench
make convert      # taxonomy CSV -> data/taxonomy.yaml
make validate     # Validate taxonomy against schema
make test         # Run tests
```

## Panel Experiment (experiments/panel_01/)

An independent three-judge classification experiment applying the taxonomy to 34
benchmark-derived evaluation cases. Raw LLM responses are not included; only the
experiment design, frozen taxonomy, and revised results are retained.

**Judges**: GPT-6-astra (OpenAI), Claude Opus 5.5 (Anthropic), Gemini 3.1 Pro
(Google).

**Key results** (24 dev cases):

| Dimension | Attribute agreement (3-judge all-clean) | Clean classification rate |
|-----------|-----------------------------------------|---------------------------|
| Aspect | 75% (12/16) | 92% |
| Target | 91% (10/11) | 65% |
| Stage | 19% exact set match | — |

**Retained outputs**:
- `results_revised/experiment_report_corrected.md` — Full report
- `results_revised/adjudication.csv` — 79 items for human review
- `results_revised/review_queues.json` — Disagreements, ambiguities, and gaps

## Benchmarks

34 pilot cases extracted from 9 benchmarks across 5 domains.

| Domain | Benchmarks | Pilot cases |
|--------|-----------|-------------|
| Coding | deep-swe, swe-atlas (tw/qa/rf) | 13 |
| Mobile | AITK, mobile_world | 8 |
| Browser | osworldv2 | 5 |
| Tool/function | gorilla | 4 |
| Embodied | embodied_bench | 4 |

## Data Sources

- **DeepEval + LangSmith**: Framework-level evaluation constructs (`taxonomy/other sources/tests.csv`)
- **Benchmark cases**: 34 cases with provenance tracking (`data/benchmark_cases_revised.csv`)
- **AEGIS taxonomy**: Security/attack reference (`taxonomy/other sources/aegis_taxonomy.csv`)
