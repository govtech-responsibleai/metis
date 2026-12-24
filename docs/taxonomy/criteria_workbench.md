# Criteria comparison workbench

This workbench compares **evaluation criteria**, not the other taxonomy dimensions. It separates category inventory, candidate retrieval, reviewed coverage, and evidence of improvement.

## Start

From the repository root, with the project environment active:

```sh
make comparison
open reports/criteria_comparison.html
```

`init` creates the reference corpus only if it does not already exist. `build` writes the dashboard and JSON report without modifying taxonomy sources or historical experiment outputs. The HTML is self-contained and needs no server or API keys.

The initial build contains:

- The unnumbered legacy source and v2–v8. The legacy file is explicitly **not verified as v1**.
- 121 development candidates: 63 deduplicated framework constructs and 58 OCRA grader requirements.
- No human assessments and no held-out coverage claim. All imported requirements need curation, including atomicity and scope review.
- Offline TF-IDF candidate retrieval and similarity matrices. This is labelled lexical similarity, not semantic embedding.

Historical taxonomies use different layouts. The importer handles blank repeated dimension/sub-dimension cells, recognises Evaluation Aspect and Evaluation criterion, and excludes sidecar CSVs such as change maps. Label-derived IDs are stable candidate identities, not proof that a concept retained its meaning.

## Review workflow

1. Select development or held-out references and a source. Open **Review requirements**.
2. Check the requirement, scenario, required evidence, source record and exposure. Supply a curator, scope, importance and rationale. Approve only after checking atomicity and duplicate families; exclude out-of-scope or unusable items explicitly.
3. Choose a taxonomy version. Candidate retrieval suggests five criteria; search can inspect every criterion. It never assigns a coverage verdict.
4. Select coverage, matching criteria, clarity and fallback dependence. Include literal excerpts from each selected criterion's definition or selection guidance and explain the decision. A combination needs multiple criteria and an explanation of their distinct contributions.
5. Record the reviewer identity. Use separate assessors for independent decisions; adjudicators resolve disagreements. Timing is optional and includes elapsed time since opening the item, so interrupted sessions should leave it off.
6. Export the curation and reviews. Browser storage is convenient but is not the authoritative record.
7. Validate and merge the export:

```sh
python -m src.criteria_workbench import-review /path/to/criteria-review-export.json
python -m src.criteria_workbench build
```

Conflicting assessments from the same reviewer are rejected unless `--replace` is explicitly supplied after inspection. Imports are archived by content hash. Two disagreeing assessors produce an unresolved result; an adjudicator can resolve it. Disagreeing adjudicators remain unresolved. Exact agreement is a diagnostic and does not prove correctness.

The blind-order toggle hides version names and source context in the assessment pane and shuffles the case order. Other tabs still reveal versions: this is a convenience feature, not a fully blinded experimental platform. For a controlled study, assign independent assessors, avoid viewing comparison tabs before rating, and record the study protocol separately.

## Reading the results

- **Scorecard:** explicit and full coverage, completion, fallback use, ambiguous decisions, exact pairwise assessor agreement and mean recorded classification time. Full coverage includes explicit and justified combination coverage.
- **Coverage matrix:** every requirement against every available version, including unreviewed and unresolved cells. Select a cell to inspect evidence.
- **Gains/regressions:** comparisons use the same approved in-scope requirements. A change from missing/partial to explicit/combination is a gain; the reverse is a regression. Scope changes and unresolved disagreements require review.
- **Classification stability:** exact status and criterion-set agreement for approved paraphrase items carrying `variant_of`. The starter corpus supplies no validated paraphrases, so this measure starts unavailable.
- **Lineage:** label matches and additions/removals are candidates. Reviewed rename/split/merge relations explain actual concept continuity. Export reviewed relations and import with `import-lineage FILE`.
- **Similarity:** candidate overlap, not measured redundancy. Review criterion pairs as duplicate, distinct or unresolved, with a reviewer and boundary rationale. Export pair reviews and import with `import-redundancy FILE`. Disagreeing reviewers produce unresolved pairs. The report counts reviewed duplicate pairs; it does not presume unreviewed pairs are distinct.

Coverage percentages use **resolved assessments** as their denominator. Completion shows how many of all eligible requirements have those assessments. Pending curation, missing reviews and unresolved decisions are not converted into failures or successes. Out-of-scope judgements on a nominally in-scope reference remain scope disagreements, not coverage gains.

Filter by source to inspect source imbalance. No automatic overall “better/worse” label is produced, and no universal completeness claim follows from a reference corpus. Count inflation, category splits, and prettier clusters do not establish improvement.

## Paired reports and future revision gate

```sh
python -m src.criteria_workbench compare \
  --before v7 --after v8 --split development \
  --output reports/criteria_v7_v8_development.json

python -m src.criteria_workbench compare \
  --before v7 --after v8 --split heldout \
  --min-pairs 20 --max-regressions 0 --enforce \
  --output reports/criteria_v7_v8_gate.json
```

The conservative pilot gate requires complete paired assessment of the approved in-scope set, at least the explicitly configured number of pairs, no critical regression, and review of newly ambiguous or fallback-dependent classifications. The initial default of 20 pairs is a workflow setting, **not a statistical power guarantee**. `--enforce` exits 3 when review is required. The starter corpus correctly fails a held-out gate because it has no held-out evidence.

Paired coverage differences include deterministic 2,000-replicate bootstrap intervals over related-case groups when at least five groups exist. Smaller comparisons have no interval. These are descriptive intervals conditional on the reviewed corpus, not evidence of universal coverage or assessor correctness. Browser drafts do not recompute bootstrap intervals; import and rebuild before reporting them. A passing gate still needs evidence that the targeted weakness improved.

## Reference corpus and independence

The editable source is `data/criteria_workbench/corpus.json`. Each item includes:

| Field | Purpose |
|---|---|
| `id` | Persistent requirement identifier |
| `requirement`, `scenario`, `evidence` | Property to judge, concrete scenario and required evidence |
| `source`, `source_path`, `source_records`, `source_sha256`, `source_url` | Provenance; preserve original descriptions when curating |
| `group_id` | Related cases that must remain in the same split |
| `split`, `exposure` | Development/heldout and known use in refinement |
| `curation`, `curator`, `curation_note` | Pending/approved/excluded and the review rationale |
| `expected_scope`, `importance` | Scope and normal/high/critical importance |
| `concern` | Source-oriented concern area; does not assume current taxonomy groups are exhaustive |
| `variant_of` | Optional source requirement for a validated paraphrase |
| `independence_note` | Required for held-out entries; document collection and exposure history |

Add independently sourced requirements across task quality, execution, resources, reliability, safety, security and interaction. Existing local material belongs in development unless its independent status can be established. Do not turn taxonomy definitions into purported independent validation cases. Framework requirements can be compound; curate or split them before calling them atomic. Preserve `group_id` across splits and paraphrases. The validator rejects exact text duplicates across splits and split leakage within declared groups; semantic duplication still needs human review.

For a new reference revision, preserve the prior corpus in the archived reports and document edits. Assessments are bound to the entire item, taxonomy snapshot and scoring protocol by SHA-256. Changes invalidate old assessments deliberately. After intentionally revising a source, `retire-stale` archives stale assessments before a new build. Removed or renamed requirement IDs need an explicit migration rather than automatic deletion. Reviewed lineage also carries taxonomy hashes and must be revised explicitly if its endpoints change.

## Embeddings and shared maps

Embeddings are optional. The baseline works offline with the standard library. `make semantic-map` downloads a pinned public model once, then embeds text locally. No taxonomy or reference text is sent to an API.

Install optional dependencies into the project's environment when needed:

```sh
pip install -e '.[comparison,embeddings]'
python -m src.criteria_workbench embed \
  --model-path /absolute/path/to/local/sentence-transformer-model \
  --output /path/to/core_embeddings.json
python -m src.criteria_workbench build \
  --embeddings /path/to/core_embeddings.json --projection pca
```

Use an appropriate symmetric semantic-similarity model. Model files are fingerprinted; model loading disables remote custom code and automatic downloads. Core text is criterion name plus definition. Labels, source URLs and repeated parent definitions stay outside the text. `--expanded` adds examples and guidance; use the same flag for both embedding generation and build. This supports comparing sensitivity to cross-references in guidance.

For another embedding producer, export the exact document order first:

```sh
python -m src.criteria_workbench embedding-input /path/to/embedding_input.json
```

Return JSON with `documents_hash` copied from that export, `model` containing provider/model/revision provenance, and `vectors`, a numeric matrix in the exported order. The loader rejects stale document hashes, invalid dimensions, non-finite values and zero vectors. It normalizes vectors for cosine comparison.

PCA fits all versions and references jointly and reports variance retained in 2D. `--projection umap` also fits jointly, uses a fixed seed and reports neighbourhood trustworthiness. Use `--seed`, `--neighbors` and `--min-dist` for sensitivity checks; parameters are recorded in the report. For multi-model or parameter-sensitivity studies, save each generated report before rebuilding; content-addressed JSON runs are retained automatically. The dashboard does not infer completeness from plot density, empty regions, projection distances or cluster appearance.

The implementation supplies PCA and UMAP, not t-SNE or PaCMAP. No semantic model is bundled with the repository. The generated semantic report opens directly on the map; builds without embeddings retain the lexical heatmap and explicitly unavailable semantic map.

## Files and verification

```text
src/criteria_workbench/        Import, retrieval, validation, scoring, CLI and dashboard template
data/criteria_workbench/
  corpus.json                 Reference collection
  reviews.json                Validated assessments
  lineage.json                Reviewed concept relationships
  redundancy.json             Reviewed duplicate/distinct criterion pairs
  registry.json               Current inventory and source hashes
  snapshots/                  Immutable source CSV copies, named by content hash
  imports/                    Imported review exports
  retired_reviews/            Stale decisions retained after intentional revisions
  runs/                       Content-addressed JSON comparison reports
reports/criteria_comparison.html  Offline workbench
reports/criteria_comparison.json  Latest machine-readable report
tests/test_criteria_workbench.py  Evidence, denominator, lineage and version-integrity checks
```

Run `make test` and `make comparison-check`. Tests use temporary directories, not production review records. The build does not modify the existing taxonomy explorer, validation app, normalized data or experiment results.

## Automated semantic coverage exploration

```sh
pip install -e '.[comparison,embeddings]'
make semantic-map
open reports/criteria_comparison.html
# After the first download, rerun entirely offline:
python -m src.criteria_workbench semantic --offline
# Alternative shared linear projection:
python -m src.criteria_workbench semantic --offline --projection pca
```

This embeds criterion names/definitions and the existing 121 external reference candidates with `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions), pinned to revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. [Model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). It uses CPU inference, deduplicates identical text before encoding, records input truncation counts, and caches vectors against the exact document hash. Downloaded models and vectors are ignored by Git. Changing the texts regenerates vectors when running `semantic`; a regular `build` fails on stale vectors rather than silently using them.

`make comparison` reuses the cached semantic vectors when available (shared UMAP projection); `make semantic-map` uses shared UMAP by default. Both refresh the same report. Use the generated report in `reports/`, not the source template in `src/`.

The map compares any pair of versions, or displays every version in shared coordinates. Squares represent external requirements; circles represent criteria. Hover for labels, click for definitions and nearest matches, scroll to zoom, and drag the background to pan. Identical criteria may overlap. The external reference table shows the maximum original-space cosine similarity for each requirement and version, plus the paired change. Source, text, split, approved-reference and weak-match filters support focused inspection. Excluded and out-of-scope references are omitted from semantic exploration. Source balance counts expose unequal reference representation.

The default **0.45 weak-match threshold is exploratory and uncalibrated**. Moving the slider changes the potential gap list and red squares immediately; it never changes assessed coverage. Closer/further counts use a descriptive 0.01 cosine change. Neither statistic establishes improvement or statistical significance. A requirement covered by a combination may still have low nearest-single-criterion similarity. The model, wording and reference mix affect rankings. All initial references are development candidates from DeepEval, LangSmith and OCRA, not a complete or independently held-out landscape.

Export similarity comparisons to retain filters, threshold, per-version nearest matches, model provenance and build identity. Browser curation edits do not mutate the saved embedding basis; export/import and rebuild to incorporate revised text. Formal coverage scorecards remain separate and require reviewed evidence.
