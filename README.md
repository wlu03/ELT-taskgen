# ELT-taskgen

Generate ELT tasks and datasets from five source pools.

Source files -> adapters -> task definitions -> generated data.

[Offline benchmarks](benchmarks/README.md) cover draft intake, generated source
files, reference execution, and both reward comparators.

Visit ELT related repos: 
- [ELT-Eval](https://github.com/wlu03/ELT-Eval): Evaluating other data engineering benchmarks using ELT-Bench harnesses with Inkling models
- [ELT-Environment](https://github.com/wlu03/ELT-Environment): Run ELT-Bench agents on Tinker, grade their submitted ELT pipelines with hidden replay, and train on multi-turn trajectories.

## 1. Setup

Use Python 3.11 or newer and `uv`. Run these commands from `ELT-taskgen/`:

```bash
uv sync --frozen

export ELT_TASKGEN_DATA_ROOT="$PWD/../ELT-training-data"
TASKGEN_WORKSPACE="$PWD/runs/source-generation"
```

Change the data-root path if your source files are stored elsewhere. Keep an
`ELT-Bench` checkout available for the source-overlap checks used during intake.
The local generation steps below do not require model API credentials or a
cloud warehouse.

For a pip installation, `make install-pip` uses the same lockfile. To export
just its dependency constraints, run

```bash
uv export --frozen --no-emit-project --no-hashes --format requirements-txt > constraints.txt
```

## 2. Load the sources

Download or copy the source pools into
`$ELT_TASKGEN_DATA_ROOT/curation/packages_raw/`. The directory mappings are in
[config/sources.yaml](config/sources.yaml).

- [dbt](https://github.com/fivetran): Fivetran transformation packages; load a compiled `manifest.json` using the [dbt adapter](src/elt_taskgen/adapters/dbt.py).
- [dlt](https://github.com/dlt-hub/verified-sources): Verified connector sources; load a connector manifest YAML and pinned package using the [dlt adapter](src/elt_taskgen/adapters/dlt.py), currently supporting Personio, Pipedrive, and Workable.
- [SynSQL](https://huggingface.co/datasets/seeklhy/SynSQL-2.5M): Database schemas in `tables.json`, loaded using the [SynSQL adapter](src/elt_taskgen/adapters/synsql.py).
- [SchemaPile](https://zenodo.org/records/12682521): Relational schemas in `schemapile-perm.json`; load them with a prepared schema index using the [SchemaPile adapter](src/elt_taskgen/adapters/schemapile.py).
- [WikiDBs](https://zenodo.org/records/11559814): Wikidata-derived databases with `schema.json` and CSV table rows; load them with the referenced family map using the [WikiDBs adapter](src/elt_taskgen/adapters/wikidbs.py).

These adapters are installed with the project. WikiDBs supplies existing table
rows; the other sources primarily provide schemas and metadata for synthetic
data generation.

For additional real-row examples, see the [20 Hugging Face datasets](docs/training_tasks/data-sources.md)
and [how to add a data loader](docs/training_tasks/adding-a-data-loader.md).
The [OpenAlex example](examples/huggingface/load_openalex.py) builds development
inputs for the [dbt repair task](docs/training_tasks/03-dbt-debugging-maintenance.md).
It leaves the five production intake pools unchanged. The [training guides](docs/training_tasks/README.md#binary-stage-rewards)
define the proposed binary stages and give a scoring example for each task family.
Start with the [implementation roadmap](docs/training_tasks/18-implementation-roadmap.md)
for the first pilot, [100 proposed task ideas](docs/training_tasks/recipe-backlog.md)
and [hard-task selection](docs/training_tasks/14-deterministic-selection.md).

The default [candidate pool](config/candidate_pool.ingest.yaml) lists the source
entries, prepared artifacts, versions, and file hashes to load. Make sure those
files are available before running:

```bash
.venv/bin/elt-taskgen pipeline \
  --workspace "$TASKGEN_WORKSPACE" \
  --bench-root ../ELT-Bench \
  --candidate-count 6 \
  --readiness-profile draft \
  --seed 0
```

This selects six candidates across the source pools, checks their inputs, and
registers supported tasks. A compatible semantic recipe is selected
automatically. Six is the number attempted; some candidates may be refused.

To use your own source selection, add
`--ingest-manifest /path/to/pool.yaml` with a `five-source-ingest-v2` manifest.
The `draft` step creates task definitions; the next step writes the data rows.

## 3. Start data generation

Generate the datasets for every registered task:

```bash
for task_file in "$TASKGEN_WORKSPACE"/tasks/*/task_ir.json; do
  task_dir="${task_file%/task_ir.json}"
  .venv/bin/elt-taskgen generate \
    --workspace "$TASKGEN_WORKSPACE" \
    --task-id "${task_dir##*/}" \
    --replay-only \
    --no-repair-proposer || break
done
```

Each task gets five datasets: `development`, `primary`, `resampled`,
`counterfactual`, and `stress`. These commands make no LLM calls.

Find the output under `$TASKGEN_WORKSPACE/tasks/<task_id>/`:

- `task_ir.json`: source schema, relationships, output definitions, and recipe.
- `populations/<population>/rows/`: table data in JSONL format.
- `populations/<population>/rendered/`: data formatted for its assigned source backend.

These steps produce local task definitions and source data. The public
`config.yaml` and `data_model.yaml` are produced during the later task export.

## 4. Generate a composite task

The semantic profile can discover a report by connecting transformations that
accept each other's outputs. It can also select a fixed report. Each report
compiles into one mart.

| Report | Required source evidence | Dependencies in the final answer |
| --- | --- | --- |
| Discovered group report | An entity, a related fact table, a numeric measure, and a text group label | Search over group totals, eligibility, means, above/below-mean filters, and choices such as ranking or counting. The selected graph determines the task and expected output. |
| Eligible group report | An entity, a related fact table, a numeric measure, and a text group label | Sum the measure per entity and group. Keep groups with at least three measured records. Use those same groups to select the winner and compute the mean. Report the winner's margin over that mean for every entity. |
| Document balance | An invoice or order with independent line and payment tables joined by the complete document key, and an amount on each child | Sum each child table per document before joining. Subtract payments from lines and compare each gap with the mean gap across all documents, including empty ones. |

To run discovery locally, start with the checked-in Pipedrive adapter manifest. Its flow group and measure are curated fields in the offline
schema. From the repository root, use an empty working directory for the output:

```bash
work=$(mktemp -d)
.venv/bin/python - "$work/source.json" <<'PY'
from pathlib import Path
import sys

from elt_taskgen.adapters import dlt

connector = dlt.load_connector(Path("config/dlt_connectors/pipedrive.yaml"))
task = dlt.to_task_ir(connector)
Path(sys.argv[1]).write_text(task.model_dump_json())
PY

.venv/bin/elt-taskgen compose auto --task-ir "$work/source.json" \
  --seed 0 --output "$work/automatic.json"
```

Discovery starts with fields and keys supplied by the adapter. For example,
group totals have one row per deal and activity kind, while a per-deal mean
has one row per deal. A comparison can attach that mean to each group from
the same deal. A downstream operation can then count the groups above the
mean or select one of them. Changing the seed can select another graph.
Repeating a run with the same source, generator version, and seed reproduces
the selection. On this pinned Pipedrive example, seed 3 counts all eligible
activity groups. Seed 15 counts only the groups whose totals exceed the
deal's mean eligible-group total.

To inspect the choices or replay a particular one:

```bash
.venv/bin/elt-taskgen compose list --task-ir "$work/source.json" > "$work/choices.json"
jq -e 'map(select(.schema_version == "composite-proposal-v2"))[0]' "$work/choices.json" > "$work/choice.json"
.venv/bin/elt-taskgen compose apply --task-ir "$work/source.json" \
  --proposal "$work/choice.json" --output "$work/composed.json"
```

A person or agent can pick any listed binding. Listing checks the source schema.
Applying the choice builds the reference result and runs the required wrong
queries on shared counterfactual data in DuckDB. Admission requires each wrong
query to change the final graded result. The output is a private task definition
with witnesses and reference SQL. The ordinary pipeline makes its own automatic
selection and uses the same admission checks.

## 5. Verify a run

Draft intake stops after registering the tasks. To see which of the pipeline
stages (**15**) have run, inspect the workspace ledger. For a prepared task,
choose the validation command that covers the workload being measured.

```bash
.venv/bin/elt-taskgen validate --help     # 13 shared-integrity gates
.venv/bin/elt-taskgen validate-el --help  # 15 EL gates for extraction and loading
.venv/bin/elt-taskgen validate-t --help   # 16 T gates for transformation
```

The [execution model](docs/EXECUTION_MODEL.md) uses a semantic proxy (DuckDB)
plus real-runtime adapters. Offline timings cover only the paths listed in
the [benchmark instructions](benchmarks/README.md). Revalidate stage evidence
when changing the generator. The five historical schema 2.0 drives use
`duckdb-census/1` and they are not the current corpus. Current code computes
census version 2 and fails closed on their warehouse census records. Those
drives do not establish fresh upstream-source provenance or
Airbyte/warehouse/dbt runtime certification.

Keep paid review separate from local replay. The per-task budget for most
commands (default $5.00) differs from the pipeline's $7.00. For a live metrology
campaign the [runbook](docs/plans/endtoend_runbook.md) estimates about $25
with caching and recommends `--budget-per-task 60` for headroom. Record the
review profile alongside results. The [bounded agent settings](docs/plans/bounded_agents_phase3.md)
include `roles.population_adversary.session` with `measured_match_bit` off,
`repair.certify.attack_enabled` off, and `repair.routes_bounded` set to
specification, reference, and population.
