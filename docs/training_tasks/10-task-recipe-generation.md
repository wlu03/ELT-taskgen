# 10 · Generate tasks from versioned recipes

[Plan index](README.md) · [Source profiling](09-source-profiling.md) · [Difficulty scoring](11-difficulty-scoring.md)

A recipe specifies what the agent must accomplish, how source columns satisfy that requirement and how to build evidence of success. The eight recipes below are **proposed**. Build the Open Food Facts reconciliation task first. It exercises two source services, two independently checkable outputs and injected faults without requiring a live scheduler.

## What a recipe must declare

Add a private, versioned training registry alongside the existing [semantic registry](../../src/elt_taskgen/generation/recipe_registry.py). Reuse its builder and mutation interfaces where possible. Its default selection includes all registered IDs, so inserting new IDs there unconditionally could change old runs. Keep the new registry opt-in and test that legacy defaults and ordering are unchanged.

| Field | Builder obligation |
| --- | --- |
| Identity | Declare one primary category, a versioned `recipe_id`, a builder digest and a finite list of allowed parameter combinations. Use the guide's `evaluation` value as `mode`. |
| Inputs | Define each stream's role, key, grain, field types, optional references, physical mapping, backend and evidence required from the profile. Identify simulated columns and tables. |
| Public contract | Render the ticket, declared schemas, editable files, exact outputs, business rules and starter from one typed definition. Include tie, time, rounding, missing-value and duplicate rules wherever relevant. |
| Private checks | Declare the ordered output plans, independent reference, mandatory mutations, stage names, prerequisites and runner capabilities. Use the [binary stage rules](README.md#binary-stage-rewards). |
| Lineage | Bind the source revision, projection, approved profile, root records, split assignment, parameters, seeds and implementation versions to the candidate. Keep the full binding private. |

Reject unknown fields and unsupported combinations before sampling. A parameter that changes the answer must appear in the public contract. Changing a cutoff from 20 to 10, for example, must update the ticket, model descriptions, example data requirements, reference and checks together.

## Initial recipe catalog

Follow the linked guides for exact column definitions, fixtures and output keys. The middle column lists minimum role checks. The final column describes an independent calculation and one possible extension. The extension requires its own reviewed contract before it can be scheduled.

| Category and recipe | Required binding and edge case | Reference and extension |
| --- | --- | --- |
| [01 · elt](01-end-to-end-elt.md) · `departure_weather_v1` | BTS flights, optional airport lookup and station observations. Require unambiguous UTC, full 90-minute history and at most one mapping per airport. Strip prejoined weather. | Scan eligible readings for each departure and summarize all flights by airport-day. Extend to station reassignment intervals. |
| [02 · analytics](02-analytics-dimensional-modeling.md) · `label_activity_v1` | MusicBrainz directory, repeated release credits and track occurrences joined through media. Retain labels with no release. | Count distinct releases and track occurrences per label, then pick the winning release. Extend to fractional attribution across distinct labels. |
| [03 · dbt_repair](03-dbt-debugging-maintenance.md) · `annual_top_works_v1` | OpenAlex works with unique textual IDs, valid year and nonnegative citations. Require a tie across rank 20 and a short year in the suite. | Sort by citations then textual ID and independently total all works. Seed the faulty ranking only after both reports pass. Extend to venue-year partitions. |
| [04 · quality](04-data-quality-reconciliation.md) · `delivery_controls_v1` | Open Food Facts codes projected as text, simulated controls and delivered records. Enforce one control per batch and unique row numbers within each batch. | Classify records by first occurrence and compute balances including empty batches. Extend to selecting the latest complete delivery attempt. |
| [05 · incremental](05-incremental-cdc-streaming.md) · `catalog_at_batch_v1` | Open Food Facts product keys, simulated batch ledger and changes. Require identical payloads for repeated event IDs. Include empty batches. | Advance through receipt order and retain the maximum effective time and numeric ID per product. Extend to partial updates with explicit field presence. |
| [06 · orchestration](06-orchestration-recovery.md) · `selective_backfill_v1` | BTS departures, simulated requested dates and publication status. Include a healthy gap and a missing zero-flight day. | Count each requested day, then classify missing, failed and stale partitions in priority order. Extend to a dependency-ordered plan. |
| [07 · optimization](07-performance-storage.md) · `linked_place_counts_v1` | Linked OSM places, typed object IDs and project-qualified pages. Preserve isolated places and duplicates. Require paired balanced and skewed fixtures. | Count object and page sets separately. Supply a correct, slow starter. Extend to project coverage after calibrating the new baseline. |
| [08 · governance](08-governance-lineage.md) · `approved_attribute_lineage_v1` | Wikidata statements on non-person entities and a simulated property policy. Require stable claim IDs and documented or simulated times. | Select the newest permitted non-NULL statement, breaking ties by claim ID. Derive both values and lineage. Extend to effective-dated policies. |

The historical and planning examples in 05 and 06 are development exercises. The proposed 100-task target requires `live_cdc` and `live_recovery` respectively. Publish new tickets for those modes, with the live commands and persistent effects from [16](16-verifier-architecture.md). Never silently substitute the table exercises for live tasks. The optional `cleanup` mode in 04 requires actual correction or quarantine. Disable 07 when reproducible timing is unavailable.

Keep normal hidden populations nonempty for each graded report. For 06 and 08, pair an all-healthy or all-denied case with a nonempty control as supplemental evidence under the same stages.

## Enumerate candidates deterministically

1. Load the frozen [source profile](09-source-profiling.md) and [split assignments](15-deduplication-contamination.md). Only bind a recipe and complete root groups already assigned to the requested split. Resolve physical fields through a reviewed role map. Reject ambiguous names, missing coverage or relationships inconsistent with the declared grain.
2. Enumerate compatible combinations of recipe, profile, role map and allowed parameters in canonical order. Compute a private `binding_id` with the [versioned hash convention](17-corpus-generation.md). Include the recipe version, mode, profile and projection digests, split group, field mapping and parameters. Sort by `H("binding-order", seed, binding_id)`, then by `binding_id`. Use seed 42 for the pilot.
3. Visit bindings round-robin within each category. Within a binding sort eligible complete groups by `H("root", seed, binding_id, typed_root_key)` and then canonical root key. Consume the next complete group set satisfying the declared sample sizes. Record skipped groups and reasons. Never depend on SQL scan order, worker timing or filesystem order.
4. Freeze the selected roots, public contract, starter and seed inputs, then derive `candidate_id` exactly as defined in [17](17-corpus-generation.md). Generate the five populations from separate deterministic streams. Allow at most three fixture constructions per candidate, including the initial one. Retry only repairable fixture failures such as a missing distinguishing example. Keep the first passing attempt and its private digest. Never retry a poor agent score.
5. Stop at source exhaustion or the candidate budget, initially ten times the requested category allocation. Preserve rejected attempts and report shortages. Send admitted candidates to [difficulty scoring](11-difficulty-scoring.md) and [mutation testing](12-mutation-generation.md). A new seed, row sample, column rename or paraphrase can produce a different candidate with the same solution. [Deduplicate across categories](15-deduplication-contamination.md) before counting selections. One cluster contributes at most one task.

## First implementation · Open Food Facts

Start with the approved product projection in [09](09-source-profiling.md). The following fragment describes a proposed training recipe. It is private authoring metadata, outside the current intake format.

```yaml
category: quality
recipe_id: delivery_controls_v1
mode: combined
starter: provider
streams:
  controls: {backend: postgres}
  deliveries: {backend: files, format: csv}
required_marts: [row_disposition, batch_balance]
scoring:
  stages: [detection, reconciliation]
```

Freeze the synthetic controls before altering the deliveries. Keep the raw-load expectations separate from those controls. The pilot's primary batches each expect 16 deliveries. After injection they contain 16, 15 and 17. A successful load must preserve all 48 observed records, including invalid ones. The business differences must be 0, −1 and +1.

Use [the public unit test](04-data-quality-reconciliation.md#typed-fixture-and-reference) for a smaller check. In row-number order, A has `"007"`, `"7"`, `" 007 "` and a blank. Expect two accepted rows, one duplicate, one missing code and a zero difference. B has no deliveries and a difference of −5. C has distinct case variants, a NULL and a difference of +1. Keeping the last duplicate preserves totals while failing detection, earning ½. Never use these public records in a hidden population.

## Implementation boundaries and exit tests

- **Binding.** Add recipe-specific capability predicates following [recipe assignment](../../src/elt_taskgen/generation/recipe_assignment.py). Do not let an unknown training ID fall through to generic aggregation. Preserve [task identity and relationship validation](../../src/elt_taskgen/models.py).
- **Planning.** Build the complete ordered mart list before constructing the final `TaskIR`. The [current family helper](../../src/elt_taskgen/generation/recipe_admission.py) appends one model, and the current semantic path expects one managed recipe. Keep a single owner for all outputs. Run [plan validation](../../src/elt_taskgen/generation/plan_validation.py), rebuild [references](../../src/elt_taskgen/reference/solution.py) and compare against the independent calculation on each population. Reject unsupported operations and conflicting results.
- **Single-table repair.** The [current filters](../../config/filters.yaml) reject single-table, join-free plans. In the training path only, scope an exception to those two shape rules for the reviewed OpenAlex repair recipe. Require a compiling starter, a reproducible target failure, passing baseline regression checks and a trusted repair. Apply identical rules in [serial and batch intake](../../src/elt_taskgen/pipeline/generation.py). Keep the remaining filters and legacy behavior intact.
- **Export.** Use the [combined exporter](../../src/elt_taskgen/export/eltbench.py) with a clean workspace. Show the development services, connection instructions, schema files, `data_model.yaml` and one editable `elt/` project. Supply the broken or slow dbt files only when the ticket requires them. Only issue scoped development credentials. Keep expected results, mutation logs, hidden inputs and evaluator settings outside solver-readable files.
- **Acceptance.** Add tests that shuffle bindings, input rows and workers and reproduce identical selections, IDs and artifact digests. Reject unexpected extra reports, missing relationships, unauthorized split crossings and inconsistent starters. Check that unchanged legacy recipe selection still passes its tests. Require a clean [verifier replay](16-verifier-architecture.md) and a detected wrong implementation per required fault before calibration.
