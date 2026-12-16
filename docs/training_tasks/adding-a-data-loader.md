# Add a data loader to ELT-taskgen

[20 source repositories](data-sources.md) · [Task guides](README.md) · [Example loader](../../examples/huggingface/load_openalex.py) · [Inventory](../../examples/huggingface/sources.json)

A **reader** converts a pinned upstream file into typed records. A **task adapter** combines those records with relationships, populations and graded models in a `TaskIR`. A **backend** exposes a table to the agent through a service such as PostgreSQL. One Parquet reader can feed several different backends.

The runnable example below implements the reader and development inputs for [guide 03](03-dbt-debugging-maintenance.md). Sections 3 and 4 describe the additional work to register a new production source pool. The existing five-pool commands still use their original source set.

For the planned production path, read the [source qualification rules](09-source-profiling.md), [opt-in recipe design](10-task-recipe-generation.md) and [pilot acceptance run](18-implementation-roadmap.md#first-pilot-acceptance-run).

## 1. Run the OpenAlex loader

Run the following from the repository root on `workbranch` with uv and Python 3.11+. Choose an unused output directory.

```bash
uv sync --frozen
.venv/bin/python examples/huggingface/load_openalex.py \
  --download --output runs/hf-example/oa_top_works
```

The loader downloads [one compressed work shard](https://huggingface.co/datasets/Mearman/OpenAlex/blob/bdf0ed5753f3f17ec65c83bda8e55b6d2c845bea/data/works/updated_date=2025-07-30/part_0000.jsonl.gz), verifies its SHA-256 hash before decompression and reads 3,059 rows. It selects 90 works published in 2003 and 50 zero-citation works from 2016. This intentionally gives the ranking exercise a tie at the cutoff and a completely tied year. The slice represents one update shard, so these totals do not describe the complete publication years.

To reproduce it offline, provide a byte-identical copy of the shard. Its local name can differ.

```bash
.venv/bin/python examples/huggingface/load_openalex.py \
  --input /path/to/part_0000.jsonl.gz --output runs/hf-example/oa_local
diff -r runs/hf-example/oa_top_works runs/hf-example/oa_local
```

| Output | Contents | Purpose |
| --- | --- | --- |
| `works.csv` | Work ID, publication year and citations | Inspect the 140 normalized rows |
| `table.json` | Serialized `TableSpec` | Schema, types and primary key |
| `backend.json` | Serialized `BackendAssignment` | Intended PostgreSQL source |
| `development.json` | Serialized `PopulationSpec` | Development rows keyed by table |
| `source.json` | Source revision, object path, attribution, changes and hashes | Reproducibility evidence |

Keep this directory on the author side. The example does not start PostgreSQL, register a task or produce a training label. The agent eventually works through installed source services and the public specification.

### Verify the output

This checks serialized taskgen objects, file digests, key uniqueness, cohort counts and the two ties. It uses DuckDB from the existing lockfile.

```bash
.venv/bin/python - <<'PY'
import hashlib, json
from pathlib import Path
import duckdb
from elt_taskgen.models import BackendAssignment, PopulationSpec, TableSpec

root = Path("runs/hf-example/oa_top_works")
meta = json.loads((root / "source.json").read_bytes())
for name, digest in meta["artifacts"].items():
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name
table = TableSpec.model_validate_json((root / "table.json").read_bytes())
backend = BackendAssignment.model_validate_json((root / "backend.json").read_bytes())
pop = PopulationSpec.model_validate_json((root / "development.json").read_bytes())
assert table.name == backend.table == "works" and table.primary_key == ("work_id",)
assert backend.backend.value == "postgres" and pop.name.value == "development"
assert meta["training_approved"] is False
with duckdb.connect(":memory:") as db:
    db.execute("CREATE TABLE works AS SELECT * FROM read_csv_auto(?)",
               [str(root / "works.csv")])
    assert db.execute("SELECT count(*), count(DISTINCT work_id) FROM works").fetchone() == (140, 140)
    cols = [c.name for c in table.columns]
    expected = sorted(tuple(row[c] for c in cols) for row in pop.literal_rows["works"])
    assert db.execute("SELECT * FROM works ORDER BY work_id").fetchall() == expected
    assert db.execute("""
        SELECT publication_year, count(*) FROM works GROUP BY 1 ORDER BY 1
    """).fetchall() == [(2003, 90), (2016, 50)]
    ties = db.execute("""
        WITH ranked AS (
            SELECT *, row_number() OVER (
                PARTITION BY publication_year
                ORDER BY cited_by_count DESC, work_id ASC
            ) AS position
            FROM works
        )
        SELECT publication_year, min(cited_by_count), max(cited_by_count)
        FROM ranked WHERE position IN (20, 21) GROUP BY 1 ORDER BY 1
    """).fetchall()
    assert ties == [(2003, 4, 4), (2016, 0, 0)]
    print("Validated 140 unique works and both cutoff ties")
PY
```

The expected CSV digest is `d3314eceb877d5cd695edaefaf20ddb2bce163cb72137d5e29f0219cd9eebb4c`. Reserve this public fixture for development and regression testing.

For an offline smoke test, run the synthetic cases below from the repository root. They cover ordering, duplicate IDs, invalid types, tampered input, typed outputs and overwrite protection.

```bash
.venv/bin/python -m unittest examples.huggingface.test_load_openalex
```

## 2. Add another dataset

1. **Choose a selector.** Use the dataset code in [sources.json](../../examples/huggingface/sources.json). For a new repository, record its ID, full revision, example paths, input format, proposed reader, planning role, split group and related guides. `OA` identifies a dataset. `oa_top_works` identifies a specific projection.
2. **Pin all input objects.** Expand the example paths into a complete list for the chosen scope. Record file sizes and reviewed hashes. Verify each digest before parsing. Keep raw files outside Git. Record a new input identity when the upstream revision changes.
3. **Select complete groups.** Choose root entities deterministically, then gather parents, children, bridge rows and time context. Avoid independent limits on related tables. Retain ties and naturally missing references.
4. **Normalize rows.** Specify keys, data types, UTC conversion, units, null markers and permissible duplicates. Preserve leading zeros. Record every simulated control, event, policy or fault separately from observed facts.
5. **Emit typed objects.** Return one `TableSpec` and `BackendAssignment` per stream. Use a single `PopulationSpec.literal_rows` mapping with every table. Declare verified `Relationship` objects, including their optionality.
6. **Check the projection.** Validate counts, key uniqueness where promised, required references and duplicate multiplicity. Compare against independent source queries and reject unexpected schema drift.

### Choose the reader

| Format | Implementation | Failure to catch |
| --- | --- | --- |
| SQLite | Use `sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)`. Inspect table names, schema and key constraints. Stream selected rows in a stable order. | A missing database path must fail without creating an empty file. |
| DuckDB | Use `duckdb.connect(str(path), read_only=True)` on a reviewed file. Inspect tables and derived views before selecting base facts. | Both BIRD formats contain shared data. Do not split their records across training and evaluation. |
| Parquet | Pass the pinned local shard list to DuckDB `read_parquet`. Project only the required columns and filter partitions. | Missing shards can silently drop child records. |
| JSONL or gzip | Iterate UTF-8 lines with `open` or `gzip.open` and parse each with `json.loads`. Preserve array positions when meaningful. | Expanding two arrays together can multiply unrelated rows. |
| CSV, Zstandard or TPC-H `.tbl` | Inspect the decoded header, delimiter, escaping, trailing separators and null markers. Set explicit key and decimal types. | Automatic numeric conversion can merge `007` and `7`. |
| ZIP or 7z | Choose a single dated release. Check member path, size and hash before extracting into an isolated directory. Read the SQLite member. | Combining weekly versions can duplicate every entity. |
| PostgreSQL dump | Verify the upstream checksums and restore the core dump in a disposable database with the matching schema. Extract complete relational groups. | Repeated catalog credits inflate track counts after a naive join. |

### Example of a second projection

For [flight weather](01-end-to-end-elt.md), start with the three `BTS` paths. Profile the physical columns first. The exercise uses these normalized aliases.

| Stream and backend | Target columns | Required validation |
| --- | --- | --- |
| PostgreSQL `flights` | `flight_id`, `origin`, `scheduled_utc` | Unique flight, UTC timestamp and no prejoined weather answers |
| CSV `airport_station` | `airport`, `station_id` | At most one mapping per airport. Keep unmapped flights. |
| REST `observations` | `obs_id`, `station_id`, `observed_utc`, `temp_c` | Stable reading IDs, explicit units and a complete preceding 90-minute window |

If an exercise ID is missing upstream, derive it using a documented stable mapping and check collisions. The flight-to-airport mapping is optional. Station IDs repeat across readings. Resolve the latest eligible reading in the mart plan. The station ID alone cannot identify an observation.

## 3. Register a genuine source pool

**This section describes proposed changes.** The example inventory is independent of the production manifest. Introduce one `huggingface` origin and per-record selectors. A Hub-hosted DuckDB file should retain its actual provenance. Keep the measurement-only ELT-Bench anchor separate.

### A. Catalog and identity

Add `HUGGINGFACE = "huggingface"` to [`Origin`](../../src/elt_taskgen/models.py). Then add this entry under the existing `pools` mapping in [`config/sources.yaml`](../../config/sources.yaml).

```yaml
  huggingface:
    origin: huggingface
    root: ${ELT_TASKGEN_DATA_ROOT}/curation/packages_raw/huggingface
    license_per_record: true
    attribution: Reviewed Hugging Face dataset projection
    excluded: []
```

Place an approved record under a stable relative selector such as `oa_top_works`. Enforce the review outcome and permitted split in the adapter. Reject unknown selectors, path escapes, changed hashes and missing evidence. Resolve the license and attribution against the actual files. The inventory's metadata tag alone cannot authorize training.

The proposed adapter can use [`PoolSource.selection`](../../src/elt_taskgen/catalog.py) after catalog support exists. The two `reviewed_` values come from the reviewed record.

```python
from elt_taskgen.catalog import load_source_catalog

pool = load_source_catalog().pool("huggingface")
selection = pool.selection(
    "oa_top_works",
    family="openalex_works",
    license=reviewed_license,
    attribution=reviewed_attribution,
)
identity = selection.ir_identity()
```

Keep related snapshots, mirrors and equivalent tasks together when splitting. Also check for overlapping schemas and rows across the other pools.

### B. Adapter and task generation

Add `src/elt_taskgen/adapters/huggingface.py` with a deterministic `to_task_ir` entry point over local inputs. Fetch files before calling it. Consult [the WikiDBs adapter](../../src/elt_taskgen/adapters/wikidbs.py) for examples of handling provided rows. Its directory layout, license assignment and family map are specific to WikiDBs.

| Phase | Repository location | Implementation |
| --- | --- | --- |
| Read | [Model contracts](../../src/elt_taskgen/models.py) | Validate the source manifest, hash every file and deserialize tables, backend assignments and populations. Bind the source identity, family and cluster. |
| Bind | [Evidence helpers](../../src/elt_taskgen/adapters/evidence.py) | Check key and relationship types. Assign streams only to the existing `Backend` choices of PostgreSQL, files, REST, MongoDB or S3. |
| Populate | [Population validation](../../src/elt_taskgen/generation/populations.py) | Build the five populations below. Run `validate_population_coverage`. Refuse scale drift, broken required keys and missing witnesses. |
| Plan | [Recipe registry](../../src/elt_taskgen/generation/recipe_registry.py) and [assignment](../../src/elt_taskgen/generation/recipe_assignment.py) | Build validated marts and attack cases. Use one compatible semantic selection. The one-table OpenAlex example needs the ranking and annual-total plans in guide 03. |
| Verify | [Reference solution](../../src/elt_taskgen/reference/solution.py) and [admission](../../src/elt_taskgen/generation/recipe_admission.py) | Rebuild references after finalizing the plans. Confirm that each required wrong implementation fails an intended case. |
| Export | [Combined exporter](../../src/elt_taskgen/export/eltbench.py) | Publish only the schemas, instructions, model contract and permitted starters. Install development source services. Keep private answers and replay fixtures outside the solver mount. |

### C. Five populations for each task

| Population | Construction | Acceptance check |
| --- | --- | --- |
| Development | Small slice that exposes the intended behavior | The agent can reproduce the symptom through the available service. |
| Primary | Complete unseen entities from the reviewed training partition | Check raw counts and independently computed outputs. |
| Resampled | Different entities within the same task family | Match declared primary scale per table using complete groups. |
| Counterfactual | Controlled records that distinguish correct and plausible wrong implementations | Every required wrong implementation fails at least one intended check. |
| Stress | Skew, larger groups or repeated links within resource limits | Preserve the semantics and measure runtime separately if claimed. |

The loader in section 1 supplies development only. Reusing those records with five different seeds would leak data. Keep all five populations of an instance in the same split and count them as one task.

### D. Registration and provenance

1. In [`cli.py`](../../src/elt_taskgen/cli.py) add a standalone command in `build_parser()`. Model the interface on `cmd_ingest_wikidbs`. Include listing, selector, workspace, seed and dry-run options. A dry run performs validation without registering anything. The proposed name `ingest-huggingface` is not available yet.
2. In [`provenance.py`](../../src/elt_taskgen/provenance.py) construct `SourceIdentity` with pool, origin, selector, upstream URL and revision, source digest and digest kind, adapter name, version and digest, license and evidence locator. Include `ingest_manifest` and `source_catalog` among the selection inputs. Bind the loader and the projection spec by digest. Use `provenance_for_task` on the final task. The example's `source.json` is evidence for this step, not a replacement for the record.
3. Load the repository's [contamination index](../../src/elt_taskgen/verification/contamination.py) through [pipeline generation](../../src/elt_taskgen/pipeline/generation.py). Run `check_pre`, report coverage and refuse fatal collisions before registration. Missing benchmark fingerprints do not establish a clean split.
4. Follow `_register_prepared_sources` in [`ingest_manifest.py`](../../src/elt_taskgen/ingest_manifest.py). Recheck inputs and compatibility under the coordinator lock. Register without silently overwriting an existing task, use `publish_or_confirm` for provenance and require `load_current` on replay. Keep incompatible retries out of the workspace.
5. Add the adapter to [`pipeline_readiness.py`](../../src/elt_taskgen/pipeline_readiness.py) at the configured stage module list and intake provenance gate. Update the source allowlist in [`pipeline/corpus.py`](../../src/elt_taskgen/pipeline/corpus.py) when exposing source requirements. Keep the pool out of default generation until approved.

Once the proposed adapter registers a complete task, the existing downstream commands apply to its actual ID. These commands require a registered workspace, so the development directory from section 1 is insufficient.

```bash
.venv/bin/elt-taskgen generate --workspace "$WORKSPACE" --task-id "$TASK_ID" \
  --replay-only --no-repair-proposer
.venv/bin/elt-taskgen reference-run --workspace "$WORKSPACE" --task-id "$TASK_ID" \
  --replay-only --no-repair-proposer
```

### E. Mixed manifests and packaging

The current `five-source-ingest-v2` and `selected-source-ingest-v3` formats have closed source sets. Preserve their old receipts, roster checks and source-count semantics. Avoid extending `FIVE_ORIGINS` in place. Start with standalone intake and introduce a versioned mixed-pool manifest when ready.

- Define a typed entry for the reviewed snapshot, extraction manifest, adapter pin and checksums. Add entry and receipt validation, selection and preflight checks.
- In [`ingest_manifest.py`](../../src/elt_taskgen/ingest_manifest.py), review `_entry_artifacts`, `_primary_artifact`, `_adapter_module`, `_builder`, `_validate_task`, `_identity`, `_scan_preflight` and `select_candidate_manifest`. Recheck input hashes at registration.
- If the inventory becomes a runtime resource, package its approved version through [`setup.py`](../../setup.py) and [`MANIFEST.in`](../../MANIFEST.in) and resolve it with [`resource_path`](../../src/elt_taskgen/package_resources.py). Keep database files and private populations out of the package.
- Changes to package Python, the lockfile or catalog can change pinned identities. Recompute new pins with the repository's current generator and catalog digest tooling. Preserve historical receipts and test older manifests separately.

## 4. Acceptance checklist

- [ ] Confirm the projection has permission for the requested use. An evaluation-only, conditional or design-only selector cannot enter the training queue accidentally.
- [ ] Validate a real pinned object, a tampered object, a duplicate key, a missing required parent and a wrong field type.
- [ ] Re-run offline. The same input and loader produce the same row order, counts and output hashes.
- [ ] Test an optional parent, legitimate duplicate and an empty relation where the task permits them.
- [ ] Declare the [binary reward stages](README.md#binary-stage-rewards) and any prerequisites for the ticket. Loading an additional dataset or generating another population leaves the stage count unchanged.
- [ ] Exercise all five populations. Require an independent oracle and at least one discriminating test per intended fault.
- [ ] Confirm a fatal collision refuses registration, an identical retry is safe and a changed digest is rejected.
- [ ] Test dry-run isolation, a fresh registration, provenance reload, public export and actual hidden replay.
- [ ] Run both the installed-package and checkout tests. Verify original five-pool behavior before enabling a new mixed manifest.

These existing tests cover shared interfaces. Add loader-specific tests for the new adapter and manifest when implementing them.

```bash
.venv/bin/python -m unittest tests.test_adapter_evidence tests.test_provenance tests.test_package_resources
```
