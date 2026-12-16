# 16 · Verify a submission and issue a training reward

[Training plan](README.md) · [Binary scoring](README.md#binary-stage-rewards) · [Mutation checks](12-mutation-generation.md) · [Calibration](13-empirical-calibration.md)

**First milestone.** Run one submitted `off_load_quality` project against four hidden populations. Demonstrate that a program can produce the right batch totals while misclassifying individual deliveries. It must earn ½ and count as an unsuccessful solve. Retain both stage results so an engineer can explain the score.

This is a proposed extension. The [existing DuckDB runner](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/duckdb_grader.py#L462-L582) grades a load and a fraction of matching marts. Preserve that path for existing bundles. Explicitly select the new grader for versioned training bundles. Reject an unknown version or missing verifier before assigning a solver.

## 1. Compile the private specification in ELT-taskgen

Add `src/elt_taskgen/verification/stages.py` to validate and reduce stage checks, with a registry of named, versioned checkers. Compile the recipe's `evaluation` value into `mode`. Dispatch on category, mode and recipe version because several distinct assignments use `combined`. No check accepts executable code supplied by a candidate.

Write `private/<candidate_id>/verification.json` with schema `verification-v1`. Bind it to the release index using the [corpus identity rules](17-corpus-generation.md). Include the task ID used by the existing exporter, ordered stages, prerequisite lists, artifact contract, checker versions, hidden cases, source, starter, expected outputs and runner digests. Verify the binding before every replay. Add this file to the trusted package manifest only. Continue checking the [public export](../../src/elt_taskgen/export/eltbench.py) for answer leakage.

The following YAML illustrates the scoring portion of the [quality pilot](04-data-quality-reconciliation.md). The compiler expands each population into one case per listed check and seals those expected case IDs.

```yaml
category: quality
mode: combined
recipe_id: delivery_controls_v1
stages: [detection, reconciliation]
requires: {}
populations: [primary, resampled, counterfactual, stress]
checks:
  detection:
    - {checker: keyed_rows_v1, model: row_disposition, key: [batch_id, row_no]}
  reconciliation:
    - {checker: keyed_rows_v1, model: batch_balance, key: [batch_id]}
    - {checker: batch_arithmetic_v1, model: batch_balance}
```

Reject empty stage lists, duplicate IDs, unbound outputs, unknown checkers, forward or cyclic dependencies and stages with no expected checks. Every expected check must receive one terminal result. A failed prerequisite marks dependent checks as blocked and the dependent stage false. An unexplained missing observation invalidates the attempt. Quarantine ambiguous failures for review. Never infer a pass from an empty result list.

### Preserve the evidence needed for a comparison

- Generate reference results from the finalized plans and validate them against an independent implementation. For the pilot, group delivered records by batch and trimmed case-sensitive code, choose the smallest row number and count outcomes independently against every control batch. The agent's own disposition report cannot serve as the source of expected totals.
- Keep the existing [gold checks](../../src/elt_taskgen/reference/gold.py). Freeze typed expected rows directly from the reference results alongside the baseline CSV. The [CSV reader](../../src/elt_taskgen/verification/upstream_eval.py#L212-L232) maps empty cells to NULL. Use typed values for identifiers, case-sensitive text and the valid empty strings in 08. Specify column types, exact integer counts, key uniqueness, row multiplicity and any allowed numeric tolerance. Ignore physical row order. Compare explicit position and run-order fields.
- Each base hidden population needs nonempty expected marts under the current gold contract. Include the all-healthy repair plan in 06 and the all-blocked feed in 08 as mandatory supplemental cases with an explicit empty expectation, exact schema and a paired nonempty case. A missing relation fails even when zero rows are expected. Supplemental cases remain inside the declared stages.

## 2. Replay in ELT-Environment

Implement `src/elt_environment/stage_grader.py` as an opt-in trusted grader. Share the taskgen reducer through the pinned package. Extract reusable replay helpers from the current DuckDB grader and leave its baseline aggregation intact.

1. Preflight all required case assets, runtime versions and resource budgets. Run the reference and [deliberately wrong implementations](12-mutation-generation.md) before calibration. Refuse a candidate if a required wrong answer survives.
2. Give the solver only the development environment and public ticket. Collect the project once through [the artifact collector](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/runner.py#L219-L261). Seal the file manifest and registered connection settings. Verify allowed starter edits. Stop development jobs and revoke solver access before hidden replay.
3. For each hidden case start fresh sources and storage. Restore the submitted configuration, sync, record trusted receipts and counts, then run the same dbt artifact with the [isolated replay settings](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/duckdb_grader.py#L94-L125). Keep the answer key outside the submission container. Persist state only within a declared live sequence. Always clean up, even after interruption.
4. Read actual schemas and rows from the trusted warehouse connection. The [current result reader](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/duckdb_grader.py#L70-L92) caps each report at 100,000 rows. Bound expected report sizes accordingly until a streaming comparator exists. Detect excess rows explicitly. Never grade a truncated prefix.
5. Compute every independent stage that has evidence. Apply prerequisites and average the final Boolean values once. Only `elt` in the worked examples awards ingestion credit. In the other examples a solver-caused missing input fails the output checks that require it. Keep baseline EL and T measurements separate.

## 3. Bind each checker to observable evidence

Each named stage requires all its checks to pass on every applicable case. The linked tickets specify exact output columns and edge cases.

| Category and mode | Stage evidence |
| --- | --- |
| [`elt`](01-end-to-end-elt.md) · `combined` | `ingestion` checks all three syncs and raw counts. `transformation` requires `ingestion` and both exact reports, one row per flight and reconciled departures and matches. |
| [`analytics`](02-analytics-dimensional-modeling.md) · `combined` | `results` checks counts, winners and ties after repeating credits. `modeling` checks declared columns and exactly one record per directory ID, including inactive labels. |
| [`dbt_repair`](03-dbt-debugging-maintenance.md) · `seeded_regression` | `bug_fix` checks all target ranking cases including permuted ties. `regression` checks previously correct outputs, annual totals and both public schemas. First prove the starter fails a target and passes regression. |
| [`quality`](04-data-quality-reconciliation.md) · `combined` | `detection` checks every row decision. `reconciliation` checks all totals, including undelivered batches, and both arithmetic identities. For `cleanup` replace reconciliation with `remediation`, verifying every correction or quarantine and conservation of valid rows. |
| [`incremental`](05-incremental-cdc-streaming.md) · `history_snapshot` | `state` alone checks every product at every receipt boundary against an independent prefix replay, including tombstones, retries and late events. |
| [`orchestration`](06-orchestration-recovery.md) · `repair_plan` | `plan` compares repair dates, reasons and run order. `correctness` compares every requested daily total and excludes other dates. |
| [`optimization`](07-performance-storage.md) · `timed_regression` | `correctness` checks all place IDs and both counts, including timed inputs. `performance` requires `correctness` and both median time ratios at most 0.80. |
| [`governance`](08-governance-lineage.md) · `policy_output` | `policy` requires exact allowed schemas and no blocked or unknown property in either report. `correctness` checks the complete approved feed. `lineage` checks each published value and exact winning claim one-to-one. A disclosure blocks release. Compute the three scores independently. |

### Additional runners

- **`live_cdc`** tests `state` after each persisted batch, `idempotency` on repeated delivery and `recovery` after interruptions around checkpoint commits. Withhold future events. Verify durable rows, cursors and writes from controlled initial snapshots.
- **`live_recovery`** tests `recovery` through scheduler completion and retry traces, `correctness` through persisted partition contents and `isolation` through unchanged checksums and zero writes outside the repair set. Agent-authored DAGs require a separate artifact collector and sandbox. The existing SQL collector cannot establish this behavior.
- **Timing** uses restored copies, fixed resources, one warm-up and seven paired runs per workload in seeded order. Measure the full dbt transformation including staging, excluding ingestion. Record all timings. Before accepting a host, run the baseline against itself. For the pilot, require the ratio of the larger to the smaller baseline median to be at most 1.05 on each workload. Reject unstable controls before measuring agents. An ordinary slow candidate remains a valid result.
- **Live permissions** require separate roles and a trusted access log. Until available, grade only the published data and lineage in 08.

### Execution contracts for the two live pilots

The planned 05 and 06 live modes use the same dbt submission shape as the static guides. Publish new tickets, starter relations, service commands and failure semantics for those modes. The operator can advance a development case by one step, replay the previous step, restart or reset. The evaluator owns the hidden schedule and observes effects independently. The following traces are public test designs. Vary keys, counts, time order and interruption points in private cases.

**05 · Product changes.** Supply the current batch, last committed cursor and prior state including each winner's effective time and numeric event ID. Require `catalog_current(product_code, winning_event_id, winning_changed_utc, is_deleted, grade)` and a one-row `next_cursor(batch_no)` model. Retain the time and event ID in persisted state. The runner stages the proposed state and cursor, commits both atomically, then acknowledges the delivery. Interrupt once before commit and separately after commit but before acknowledgement. Redeliver on restart. Make the agent responsible for winner selection, deletion markers, cursor progression and proposing no duplicate changes. Do not silently correct its proposed state or suppress an observable duplicate effect.

| Case for product P | Expected result |
| --- | --- |
| Batch 1 delivers upsert event 9 at 10:00 | P is live with winner 9 and cursor 1. |
| Batch 2 delivers delete event 10 at 10:00 | P retains a deletion marker with winner 10. A pre-commit crash leaves state and cursor at batch 1 until replay succeeds. |
| Repeat batch 2 after lost acknowledgement | Cursor stays at 2 and the committed logical change occurs once. |
| Batch 3 delivers an upsert effective at 09:59 | P stays deleted. Cursor advances to 3. |
| Batch 4 is empty, then batch 5 delivers a later upsert | Cursor advances through both. P becomes live only in batch 5. |

Record proposed changes, the cursor before and after each call, the runner's commit receipt and the resulting state. Compare replay with a clean single delivery. To grade physical incremental writes, additionally expose an explicit change-set interface and trusted write telemetry. Do not infer write efficiency from a correct state snapshot.

**06 · Selective backfill.** Bind a fixed executor to `repair_plan` and `corrected_daily`. Publish the required upstream job edges and current status. The submission supplies the ordered actions and values. The executor runs exactly those actions against disposable partitions. Record every attempted write before enforcing scope, including a blocked attempt. Do not auto-sort a broken plan into a valid one. Refresh status and rerun the same project after interruption.

For a minimal test, days 1 and 3 need repair, day 2 is healthy, day 4 is outside the request, and the downstream rollup depends on both repairs. Interrupt after day 1 commits. A correct restart repairs only day 3, then publishes the rollup. A repeat schedules nothing. Verify the job trace, actual contents and absence of attempts to rewrite days 2 or 4. Label this capability as executing a selective backfill. Evaluating author-written Airflow DAGs requires a separate artifact protocol.

## 4. Separate solver errors from invalid labels

| Observation | Outcome |
| --- | --- |
| Reproducible model error, missing submitted output, wrong key or failed check | Valid failure for affected stages. Evaluate independent outputs where possible. |
| Absent gold, digest mismatch, failed source startup, interrupted grader, unstable timing or ambiguous failure | Invalid label. Record the reason and follow the [calibration retry policy](13-empirical-calibration.md). |
| Declared interruption injected by the runner | Verify the fault was delivered. Failure to recover is a solver failure. A broken injector invalidates the attempt. |

Write the private attempt record atomically before returning a score. Bind `candidate_id`, `content_hash`, `campaign_id`, `slot`, `attempt_index` and `attempt_id` to `evidence_digest` over the sealed submission, verifier version, fixture digests, trial measurements and check outcomes. Keep detailed logs private. Include `label_valid`, `reason`, `stages`, `passed_stages`, `total_stages`, `success` and `reward`. Invalid records retain `total_stages` and use null for stages, passed count, success and reward.

For valid attempts, `reward = passed_stages / total_stages` and `success = passed_stages == total_stages`. Calibration consumes the complete success bit. Return only the scalar reward and sanitized numerical metrics via [grade_artifact](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/grading.py#L57-L114). Map an invalid reason to `reason_code` with `label_valid=false` so the existing trainer discards the group.

## 5. Tests before rollout

Add `tests/test_stage_contract.py` in taskgen and `tests/test_stage_grader.py` in ELT-Environment. Require these cases in CI.

- Exhaust all Boolean combinations for one to three stages and both prerequisite rules. Reject missing, duplicated and non-Boolean observations.
- For 04, prove the reference earns 1, last-duplicate-wins earns ½, reversing only the difference sign earns ½ and breaking both earns 0. Repeat with reordered input and check the evidence.
- Distinguish an empty report from a missing report, an empty string from NULL, and `007` from `7`. Test an oversized report and a fast incorrect submission.
- Interrupt a grader, tamper with a digest and simulate a solver syntax error. Verify distinct classifications and no hidden files in the public tree. Require unchanged scores on legacy bundles before enabling the new path.
