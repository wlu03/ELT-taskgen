# ELT training task implementation guides

Build one runnable ELT project per assignment. Give the solver a small development environment, a business ticket and the required mart definitions. Keep hidden data, answer keys and grading instructions outside the solver mount.

Guides 01–08 each contain an agent-facing brief, exact source descriptions and model YAML, a generator implementation plan, an executable DuckDB fixture, expected rows, deliberately incorrect alternatives, scoring criteria and three extensions. Start with [the complete pipeline](01-end-to-end-elt.md) for a new build or [the ranking repair](03-dbt-debugging-maintenance.md) for a seeded project.

[Binary stage rewards](#binary-stage-rewards) · [Guide index](#choose-a-guide) · [Local verification](#local-verification)

## Before development

**Start with [18 · Implementation roadmap](18-implementation-roadmap.md).** Build [04 · Open Food Facts reconciliation](04-data-quality-reconciliation.md) end to end first. Its two reports expose different errors even when the total number of rows agrees. Use the [100 proposed task ideas](recipe-backlog.md) to expand beyond that pilot. The [example YAML](training-plan.example.yaml) is an offline design input for a future command.

| Guide | Engineering decision |
| --- | --- |
| [09 · Source profiling](09-source-profiling.md) | Which records and relationships can a recipe safely use? |
| [10 · Task recipes](10-task-recipe-generation.md) | How does a source binding produce a ticket, five populations and an answer key? |
| [11 · Difficulty](11-difficulty-scoring.md) | Which eight observable conditions apply to each worked recipe? |
| [12 · Mutation testing](12-mutation-generation.md) | Can the verifier accept different correct solutions and reject each target mistake? |
| [13 · Calibration](13-empirical-calibration.md) | How often do pinned agents solve the entire ticket? |
| [14 · Deterministic selection](14-deterministic-selection.md) | Which hard tasks fill the most slots without reusing a cluster? |
| [15 · Split isolation](15-deduplication-contamination.md) | Which inputs and solutions must stay together or outside training? |
| [16 · Verifier architecture](16-verifier-architecture.md) | What evidence proves that each stage passed? |
| [17 · Corpus generation](17-corpus-generation.md) | How are inputs, IDs, retries, budget, artifacts and release decisions reproduced? |
| [18 · Roadmap](18-implementation-roadmap.md) | Which work packages can start now, and what must each demonstrate? |

The proposed pilot sends candidates with at least six of eight verified features to calibration. Candidates with one to six complete solves in 20 valid attempts meet the empirical threshold. Zero solves requires feasibility review. Rank only eligible candidates within the requested modes. A shortage stays visible. These choices govern **task selection**. The [stage average](#binary-stage-rewards) governs **agent reward**.

## Choose a source

Start with the [20 Hugging Face repositories](data-sources.md) for dataset links, pinned revisions and sampling rules. Follow [Add a data loader](adding-a-data-loader.md) to run the [OpenAlex reader](../../examples/huggingface/load_openalex.py) and see how a production adapter would connect to the catalog, populations, registration and grading. The [machine-readable inventory](../../examples/huggingface/sources.json) contains example paths for all 20 datasets.

## Choose a guide

The allocation is a proposed first 100 training tasks. For 05 and 06, the first deliverables below are static prototypes. The [full target](17-corpus-generation.md) requires live execution for those 18 slots. The repository contains the designs and synthetic examples. No live service, released benchmark or completed training run is implied.

| Guide | Example task | Slots | First deliverable |
| --- | --- | --- | --- |
| [01 · End-to-end ELT](01-end-to-end-elt.md) | `bts_flight_weather` | 25 | Join three sources and publish two time-aware reports |
| [02 · SQL, analytics and dimensional modeling](02-analytics-dimensional-modeling.md) | `mb_label_activity` | 20 | Count releases and tracks at the label grain |
| [03 · dbt debugging, maintenance and refactoring](03-dbt-debugging-maintenance.md) | `oa_top_works` | 15 | Repair a top-20 report while retaining annual totals |
| [04 · Data quality and reconciliation](04-data-quality-reconciliation.md) | `off_load_quality` | 10 | Reconcile independent controls with all received rows |
| [05 · Incremental loading, CDC and streaming](05-incremental-cdc-streaming.md) | `off_product_changes` | 10 | Reconstruct catalog state at each receipt boundary |
| [06 · Orchestration and recovery](06-orchestration-recovery.md) | `bts_daily_backfill` | 8 | Plan selective repairs and produce corrected totals |
| [07 · Performance and storage optimization](07-performance-storage.md) | `osm_link_report` | 7 | Reduce join work while retaining exact results |
| [08 · Governance, lineage and specialized tasks](08-governance-lineage.md) | `wd_public_attributes` | 5 | Publish approved values and their exact provenance |

## Binary stage rewards

**Training reward = passed stages / declared stages.** Each stage earns 1 when every required check passes on every applicable hidden case. One failed check makes that stage 0. All stages count equally. A task is solved only when all stages pass.

| Declared stages | Possible rewards | Example |
| --- | --- | --- |
| 1 | 0, 1 | A single SQL answer passes every comparison or earns 0. |
| 2 | 0, ½, 1 | Fixing a ranking while breaking the annual report earns ½. |
| 3 | 0, ⅓, ⅔, 1 | Correct state and safe retries with a failed restart earn ⅔. |

### Choose stages from the ticket

The middle column describes the worked example in each guide. Use the last column when the agent receives a different assignment. Declare the stages **before** running the agent.

| Family | Worked example | Other assignments |
| --- | --- | --- |
| [01 · ELT](01-end-to-end-elt.md#reward-and-release-criteria) | Ingestion, transformation | A load-only task has one ingestion stage. |
| [02 · Analytics](02-analytics-dimensional-modeling.md#reward-and-release-criteria) | Results, modeling constraints | A query-only task has one results stage. |
| [03 · dbt repair](03-dbt-debugging-maintenance.md#reward-and-release-criteria) | Bug fix, regression preservation | A refactor can require a structural change and preserved outputs. |
| [04 · Quality](04-data-quality-reconciliation.md#reward-and-release-criteria) | Detection, reconciliation | Use detection and remediation for a cleanup task. Detection alone is binary. |
| [05 · Incremental loading](05-incremental-cdc-streaming.md#reward-and-release-criteria) | State correctness | Live CDC uses state correctness, idempotency and recovery. |
| [06 · Orchestration](06-orchestration-recovery.md#reward-and-release-criteria) | Repair plan, corrected totals | Live execution uses recovery, correctness and isolation. |
| [07 · Optimization](07-performance-storage.md#reward-and-release-criteria) | Correctness, performance | For storage, replace timing with the stated storage target. |
| [08 · Governance](08-governance-lineage.md#reward-and-release-criteria) | Policy compliance, output correctness, lineage | A lineage-only assignment has one lineage stage. |

### Score an attempt

1. Take the stage names and prerequisites from the private design record. Publish the deliverables and acceptance criteria in the ticket. Keep the test inputs and answers private.
2. Combine all checks within a stage using logical AND. Count the stage once regardless of the number of models, rows, hidden populations or retries. Preserve the detailed results for debugging.
3. A failed prerequisite sets the dependent stage to 0 and leaves the denominator unchanged. For example, a fast but incorrect query earns 0/2. A required output missing because of the submission fails its checks.
4. If a runner fails, reference data is missing or a required measurement is unreliable, mark the attempt invalid and exclude it from training. Never drop a stage to salvage a score.
5. Record the stage results, reward and full-task success separately. Retain the original EL and T metrics for comparison. Only tasks that declare ingestion award a point for loading data.

The following example computes the reward from verified Boolean results. Run it only for a valid attempt. A checker must have evaluated all required cases before reporting `True`. List prerequisites before their dependents.

```python
def score(stages, checks, requires=None):
    requires = requires or {}
    names = set(stages)
    if not stages or len(names) != len(stages) or set(checks) != names:
        raise ValueError("Expected one result per declared stage")
    if not set(requires) <= names:
        raise ValueError("Unknown dependent stage")
    passed = {}
    for name in stages:
        parents = requires.get(name, [])
        if not set(parents) <= passed.keys():
            raise ValueError("Prerequisites must be declared earlier")
        if type(checks[name]) is not bool:
            raise ValueError("A stage must pass or fail")
        passed[name] = checks[name] and all(passed[p] for p in parents)
    return {
        "stages": passed,
        "reward": sum(passed.values()) / len(stages),
        "success": all(passed.values()),
    }


assert score(["results"], {"results": True})["reward"] == 1
assert score(["results"], {"results": False})["reward"] == 0
assert score(["bug_fix", "regression"],
             {"bug_fix": False, "regression": True})["reward"] == 1 / 2
assert score(["correctness", "performance"],
             {"correctness": False, "performance": True},
             {"performance": ["correctness"]})["reward"] == 0
assert score(["state", "idempotency", "recovery"],
             {"state": True, "idempotency": True, "recovery": False})["reward"] == 2 / 3
```

### Existing grader compatibility

This section specifies the training design. The [current DuckDB grader](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/duckdb_grader.py#L480-L582) still computes the [baseline reward](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/duckdb_grader.py#L317-L324) as `(EL + T) / 2`, where T is the fraction of models passing every hidden population after a successful load. A successful load with one of two reports correct earns 0.75 there. The new ELT training rule gives ingestion 1 and transformation 0, for **0.5**. Keep these scores in separate fields. The private `scoring` blocks in the guides are design examples only. The CLI and runtime have not changed.

## Implementation order

1. **Build the shared adapter and reference path.** Start with 04, then implement 01 and 02. Use the inline synthetic fixtures to develop the model logic before connecting to real source snapshots. Preserve existing five-source intake checks. The proposed Hugging Face projections require a separately reviewed adapter.
2. **Add starter projects.** Implement 03 with a reproducible failing starter and an unrelated regression report. Give the solver explicit permission to edit the supplied dbt code.
3. **Add table-based tasks.** Implement the table versions of 05, 06 and 08 with typed comparison and supplemental empty cases. Label the resulting capabilities as history reconstruction, backfill planning and output-policy checks.
4. **Add execution evidence.** Enable 07 only after timing has been calibrated. Add separate replay, recovery and access-control runners when measuring actual side effects. Keep their scores distinguishable from the original ELT reward.

## Shared implementation contract

The base revisions reviewed were [ELT-taskgen at ece00e6](https://github.com/wlu03/ELT-taskgen/tree/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc) and [ELT-Environment at 7b499e7](https://github.com/wlu03/ELT-Environment/tree/7b499e7b390cab83b896426f1b774e732f1d152c). Paths in individual guides are relative to these checkouts.

### The solver workspace

| Installed path | Contents | Solver access |
| --- | --- | --- |
| `/workspace/config.yaml` | Declared inputs, connector definitions, destination and scoped settings | Read |
| `/workspace/documentation/README.md` | Task instructions, delivery constraints and relationships | Read |
| `/workspace/documentation/` | Connector, connection and job guidance | Read |
| `/workspace/schemas/*.csv` | Input column names and descriptions | Read |
| `/workspace/data_model.yaml` | Target grain, field semantics and tie rules | Read |
| `/workspace/check_job_status.py` and `profiles.yml` | Runtime helper and installed dbt profile | Harness-managed |
| `/workspace/elt/main.tf` | Terraform starter | Preserve provider and add configuration |
| `/workspace/elt/dbt_project.yml` and `models/` | One dbt project with source declarations and model SQL | Create or edit |

Use the [combined export](../TWO_STAGE_RLVR_CONTRACT.md) with a single task ID. Publish only the solver instructions and required inputs in the installed public tree. The running example uses the [DuckDB worker conventions](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/agent_worker.py#L40-L66). Cloud destination namespaces and the [local artifact proxy](../INTERFACES.md) have their own contracts.

### Authoring work

| Step | Implementation point | Required result |
| --- | --- | --- |
| Source intake | [adapters](../../src/elt_taskgen/adapters) and [provenance](../../src/elt_taskgen/provenance.py) | Typed inputs, bounded complete groups, snapshot digest and legitimate source identity |
| Eligibility | [recipe assignment](../../src/elt_taskgen/generation/recipe_assignment.py) | Check required roles, key types and relationship grain before selection |
| Planning | [registry](../../src/elt_taskgen/generation/recipe_registry.py) and [admission](../../src/elt_taskgen/generation/recipe_admission.py) | Validated plans and at least one distinguishing example for every required wrong implementation |
| Gold | [reference solution](../../src/elt_taskgen/reference/solution.py) and [gold](../../src/elt_taskgen/reference/gold.py) | Deterministic outputs for every population and an independent check |
| Installation | [exporter](../../src/elt_taskgen/export/eltbench.py) and [workspace](../../src/elt_taskgen/training/workspace.py) | Immutable public specification, editable project and fresh isolated attempts |
| Replay | [artifact collector](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/runner.py#L219-L261) and [DuckDB grader](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/duckdb_grader.py#L480-L582) | One submitted project replayed privately, valid EL and T metrics and any declared additional evidence |

Register new training recipes in the [opt-in registry](10-task-recipe-generation.md), preserving the legacy recipe list. For every new recipe, validate the bindings, construct the counterexample rows, build the planned marts and certify their effects. A multi-mart case can require an explicit multi-output builder. The single-family recipe path can append an extra mart to an existing task. Assert the final set of graded models and preserve ordering for dependencies. Do not add unapproved fields to the existing manifest or task schema. The private YAML in each guide names proposed orchestration options.

### Data isolation and acceptance

- Keep the examples in this documentation out of training and evaluation. Source a disjoint held-out population after pinning terms, revisions and component provenance. Group related templates, mirrors and solution-equivalent variants before splitting.
- Let the solver exercise a development fixture. Reserve primary, resampled, counterfactual and stress fixtures for fresh private replay. One task with five populations still counts once.
- Require a working trusted solution. Check that every intended wrong implementation fails a relevant case and that unrelated valid alternatives remain eligible. Separate infrastructure failures from candidate failures.
- Use the [binary stage rules](#binary-stage-rewards) for training. Verify the expected score for a trusted solution and at least one known failure per stage. A performance or recovery claim needs evidence from a live run.
- Log the instance ID, source revision and digest, family and split, declared objective, starter digest, reference digest, grader version, valid-label status, declared stages, per-stage results, training reward, full-task success and baseline EL and T metrics. Keep grader data outside solver messages and training inputs.

### Local verification

In guides 01–08, run **Run this check** from the repository root with Python 3.11+ and uv. The check extracts the inline SQL and expected JSON, executes in memory, and compares ordered columns and unordered rows including duplicates. It does not require a model API or external warehouse. Inspect executable documentation before running it.

Use these commands to check the existing generator interfaces.

```bash
uv sync --frozen
.venv/bin/python -m unittest tests.test_recipe_registry tests.test_recipe_admission tests.test_export tests.test_public_specification
```

These existing tests cover shared generator behavior. Implement the task-specific tests in each guide before marking any proposed recipe ready.
