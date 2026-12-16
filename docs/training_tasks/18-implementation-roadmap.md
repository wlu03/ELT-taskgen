# 18 · Implementation roadmap for hard ELT training tasks

[Guide index](README.md) · [100 task ideas](recipe-backlog.md) · [Run configuration](training-plan.example.yaml) · [Binary rewards](README.md#binary-stage-rewards)

**Start with one complete Open Food Facts reconciliation task.** It needs two inputs, two independently verifiable reports and no scheduler. It tests the entire path from an approved snapshot to a replayable reward. Once it works, add the seven other families and expand the number of independent problems.

The eventual target is **100 measured hard training tasks**, with a separate validation partition. A release needs 100 independent qualifying clusters that can satisfy all eight quotas. One hundred drafts cannot guarantee that outcome. Stop before paying for solver trials if the eligible pool cannot meet the quotas even under perfect calibration.

## Four numbers with different meanings

| Number | Decision | Example |
| --- | --- | --- |
| Stage reward | How much of the assignment the agent completed | One of two stages passes → ½ |
| Feature hits | Whether the generated task warrants calibration | Six verified features out of eight → eligible |
| Full solves | Whether a qualified task is hard for the frozen solver roster | Four complete solves out of 20 → hard |
| Selected count | How many independent eligible tasks enter the corpus | Two near-duplicates in one cluster → at most one slot |

One task can have a high average reward and a low solve rate. Keep both measurements. The [structural criteria](11-difficulty-scoring.md), calibration thresholds, six starting source projections, quotas and execution limits are pilot choices. Version changes after the first measurement. Do not move a threshold just to fill a shortfall.

## What is already available

At [taskgen e0e959d](https://github.com/wlu03/ELT-taskgen/tree/e0e959d0765407e4275b563b44f2ae4ab27d5b16) and [ELT-Environment 7b499e7](https://github.com/wlu03/ELT-Environment/tree/7b499e7b390cab83b896426f1b774e732f1d152c), the existing implementation provides five source pools, 25 registered semantic recipes, population utilities, reference execution, contamination checks, separate EL/T measurements and a combined DuckDB replay path. The [catalog](data-sources.md) adds 20 pinned repository identities with 47 example paths. The [OpenAlex example](../../examples/huggingface/load_openalex.py) prepares development data only.

All eight worked task recipes, the new stage runtime and the training command group are proposals. The fixture SQL, [mutation example](12-mutation-generation.md#pilot-check-for-open-food-facts), [scoring function](README.md#score-an-attempt) and [selector example](14-deterministic-selection.md#executable-example) can be tested offline today. They cannot certify a working cloud pipeline or a live recovery task.

## Build order

The following work packages are small enough to review independently. Each has an observable exit condition. Proposed module names belong to taskgen unless an ELT-Environment path is specified.

| Order | Owner and change | Depends on | Evidence required to merge |
| --- | --- | --- | --- |
| 0 | **Contracts.** Define strict versioned models in `training/contracts.py` for the [run plan](17-corpus-generation.md), source receipts, recipe, candidate, verifier, attempt and decision. Reserve an opt-in CLI namespace. | Existing checkout | Parse the example, reject extra or duplicate fields and unknown modes. Identical canonical inputs reproduce IDs. Historical manifests have identical outcomes. |
| 1 | **Data.** Implement [09](09-source-profiling.md) with an OFF projection, local object manifest, column probes and review receipts. Use the [adapter walkthrough](adding-a-data-loader.md) for production registration. | 0 | Read an approved local slice twice without download. Identical roots, rows and hashes. Reject changed data, missing evidence and lossy codes. |
| 2 | **Isolation.** Implement [15](15-deduplication-contamination.md) in `corpus/training_splits.py`. Assign semantic and source groups before generating rows. Build the protected index. | 0, source profiles | Mirrors and sibling templates never cross splits. Missing required coverage blocks release. Validate graph behavior on a synthetic cross-category bridge. |
| 3 | **Generation.** Implement [10](10-task-recipe-generation.md) through a separate `generation/training_recipes.py` registry. Build the two OFF reports, five populations and independent oracle. | 1–2 | Proposed `delivery_controls_v1` compiles and runs. Correct results match the oracle, including received-versus-expected differences of 0, −1 and +1 in the private primary pilot. |
| 4 | **Grading.** Implement [16](16-verifier-architecture.md) in taskgen and ELT-Environment. Collect one submission and run isolated private replay with typed answers. Keep the old grader selectable. | 0, then 3 for integration | Trusted and alternative solutions earn 1. Detection-only and reconciliation-only solutions earn ½. Both wrong earn 0. An unhealthy grader emits no label. |
| 5 | **Admission.** Add [12's mutation checks](12-mutation-generation.md) and [11's eight probes per profile](11-difficulty-scoring.md). Validate candidate and runner capabilities. | 3–4 | Every required defect fails its named check. Equivalent solutions pass. A surviving defect stops admission. Five hits fail the structural threshold and six pass. |
| 6 | **Selection.** Implement [14](14-deterministic-selection.md) with a global cluster ledger, fixed ranking, exact quota accounting and rejection records. | 0, 2 | Offline synthetic selection matches brute force, returns shortfalls and never substitutes difficulty bands or modes. Reversing candidate order leaves output unchanged. |
| 7 | **Calibration.** Implement [13](13-empirical-calibration.md) with a whole-project solver adapter in `corpus/training_calibration.py`. Test first with synthetic receipts. | 4–6 | A replayed 20-slot campaign yields identical decisions. Changed source, model or grader invalidates stale evidence. A valid wrong answer never receives an infrastructure retry. |
| 8 | **Packaging.** Implement [17](17-corpus-generation.md) using a separate coordinator in `pipeline/training_corpus.py`. Add plan, build, resume, verify and release operations. | 1–7 | Interrupted and uninterrupted builds agree. Reinstall on a clean worker, check public/private isolation, rerun gold and reproduce selected IDs. No unapproved data is published. |

Start the contracts, synthetic stage reducer and matching tests immediately. Build the data review and runtime environment in parallel. The first real training build depends on the source and runner evidence below.

## First pilot acceptance run

1. **Exercise the public fixture.** Run [04](04-data-quality-reconciliation.md#run-this-check) and the [eight-mutation smoke test](12-mutation-generation.md#pilot-check-for-open-food-facts) on synthetic records. Verify the two correct controls and all deliberately wrong alternatives. Keep these worked rows out of training.
2. **Prepare real inputs.** Pin the OFF food shard and confirm the approved product-code field. Choose 128 eligible singletons on the assigned side of the split. Follow the [population allocation](09-source-profiling.md#open-food-facts-pilot). Store synthetic controls and corruption metadata privately. If the family lands in validation, use it for development verification only and skip training calibration.
3. **Run the complete project.** Start PostgreSQL controls and a CSV delivery service. Install the ticket, schema, dbt contract and Terraform skeleton. Submit the same project once and replay it over the four hidden populations. The baseline EL check compares observed deliveries, including deliberately bad rows.
4. **Prove discrimination.** A project keeping the wrong duplicate must fail detection while reporting correct totals. A project reversing the balance sign must preserve detection and fail reconciliation. Verify outputs at row level and confirm the public mount contains no grader artifacts.
5. **Dry-run selection.** Pass synthetic calibration receipts through selection. A 4/20 example proves wiring only. Before spending on a real candidate, record the campaign lock, caps, per-call pricing and source approvals. A smoke test is successful even if a genuine solver campaign ultimately classifies the candidate as easy.
6. **Produce a handoff.** Save the source and split receipts, a public workspace inventory, reference and alternative evidence, mutation and feature reports, valid and invalid attempt examples, selection decision, clean-room reproduction log and a list of unresolved dependencies.

## Expand only after the pilot passes

| Workstream | Next implementation | Additional gate |
| --- | --- | --- |
| Table workloads | [01 flights](01-end-to-end-elt.md), [02 labels](02-analytics-dimensional-modeling.md) and the rest of [04 quality](04-data-quality-reconciliation.md) | Verify optional joins and complete bridge groups. Assert grain separately from business values. |
| Existing dbt projects | [03 ranking repair](03-dbt-debugging-maintenance.md) | Scoped single-table acceptance and permission to edit seeded files. Demonstrate pre-existing failures and unaffected regression checks. |
| Static history, planning and governance | [05 history](05-incremental-cdc-streaming.md), [06 plans](06-orchestration-recovery.md), [08 feed](08-governance-lineage.md) | Support explicit empty answers as supplemental cases. Preserve NULL versus empty strings. Output policies do not establish role enforcement. |
| Stateful execution | `live_cdc` and `live_recovery` | Persist state only within a case. Validate fault injection, replay, cursor, actual writes, checksums and job order. Neither static guide can fill these 18 live slots. |
| Timed execution | [07 optimization](07-performance-storage.md) | Establish stable controls on both workloads, verify the unchanged slow project earns ½, a fast wrong answer earns 0 and a proven fast correct answer earns 1. |
| Scale | [100 proposed obligations](recipe-backlog.md) | Give each accepted idea a contract, profile, independent oracle and mistakes. Count distinct clusters before buying rollouts. Add new obligations when coverage is short. |

## Readiness checklist

| Can proceed now | Evidence required before the next boundary |
| --- | --- |
| Contract and offline tests | Python 3.12 for the integrated environment, frozen dependencies and both repository revisions |
| Local projection work | Source files staged outside Git, checksummed object list, verified fields and usage decisions |
| Training admission | Complete protected benchmark index, source and semantic split ledgers, provenance and clean contamination scans |
| Real agent calibration | Tested image pins, services, available model revisions, explicit cost limits and campaign identity |
| Full 100-task release | Sufficient eligible clusters per category, measured live runners, all verified receipts, no unresolved conflicts and zero quota shortfall |

First-wave dataset status supplies no training approval. No model calls, usage approvals, license decisions, hardware calibration or full hard-task yields can be inferred from the example configuration.

## What to test now

Run these existing tests from the taskgen root. The proposed new modules need their own tests as specified above.

```bash
uv sync --frozen
.venv/bin/python -B -m unittest \
  tests.test_corpus tests.test_recipe_admission tests.test_filters_batch \
  examples.huggingface.test_load_openalex tests.test_contamination_coverage \
  tests.test_recipe_registry tests.test_population_manifest \
  tests.test_public_specification tests.test_calibration
```

For the implementation CI, add a second job in ELT-Environment using the pinned local taskgen package. Exercise the collector, replay, stage aggregation, failure attribution and trainer integration. Run legacy golden comparisons separately. Keep new functionality behind the training command and release type until both suites agree on unchanged legacy behavior.
