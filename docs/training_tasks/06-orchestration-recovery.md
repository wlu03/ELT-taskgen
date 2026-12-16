# 06 · Orchestration and recovery

[All eight guides](README.md) · **8 of 100 proposed tasks** · Example `bts_daily_backfill`

Determine exactly which partitions need repair and in which order. Separate a correct repair plan from evidence that a job resumed safely after failure.

**Completion rule.** Grade the ordered plan and corrected totals first. Require a second, instrumented execution test for an operational recovery claim.

This is a build specification. The DuckDB example is executable on synthetic records. The named recipe and task below are proposed additions. Keep this guide on the author side. Its answer and fixture are public examples, so exclude them from the actual evaluation split.

## 1. What the agent receives

Give the agent one installed development workspace, a short launch instruction and one editable `elt/` project. The agent receives the provider declaration in `elt/main.tf`. It creates the dbt project, source declarations and models.

### Launch instruction

> Work in /workspace. Read documentation/README.md, config.yaml, schemas/ and data_model.yaml. Make changes under elt/ only. Preserve the supplied Terraform provider block. Configure Airbyte and sync all listed streams. Create a dbt project in elt/ using profile elt_environment. Run dbt and verify every required table. Leave one runnable Terraform and dbt project in elt/.

### Ticket in `documentation/README.md`

> A failed nightly job left gaps in a reporting table. Produce a repair plan for the requested dates and a corrected daily report. Avoid scheduling successful partitions whose counts already agree with the source.

### Source contract

| Stream | Staged as | Grain and constraints |
| --- | --- | --- |
| `daily_status` | PostgreSQL | At most one record per existing partition. A missing record means that no partition was published. |
| `departures` | PostgreSQL | One row per flight, including days outside the request. |
| `requested_days` | Flat file (CSV) | One row per requested UTC day. Gaps are allowed. |

Expose development rows through the configured backends. Install `config.yaml` with attempt-scoped settings, the standard connector guides, job-status helper and dbt profile. Each `schemas/<stream>.csv` uses the header `column_name,column_description`. All fields are non-null unless marked nullable. Timestamps use UTC.

**`schemas/daily_status.csv`**

```csv
column_name,column_description
day_utc,Date. Published partition date.
state,Text. Either complete or failed.
published_count,Integer. Number of published flight rows.
```

**`schemas/departures.csv`**

```csv
column_name,column_description
flight_id,Text. Unique flight key.
day_utc,Date. Departure day in UTC.
```

**`schemas/requested_days.csv`**

```csv
column_name,column_description
day_utc,Date. Unique requested date.
```

### Output contract in `data_model.yaml`

```yaml
models:
- name: repair_plan
  description: One row per requested partition needing repair. Exclude every other day.
  columns:
  - name: day_utc
    description: Requested UTC day.
  - name: reason
    description: Use missing if the status row is absent, failed if its state is failed, otherwise stale if published_count
      differs from the source count. Apply those conditions in that order.
  - name: run_order
    description: Consecutive integers from 1 in ascending order of repair date.
- name: corrected_daily
  description: One row per requested day, including healthy days and days without flights.
  columns:
  - name: day_utc
    description: Requested UTC day.
  - name: flight_count
    description: Number of departures on this date, including zero if none.
```

| Target model | Comparison key | Rows in the example |
| --- | --- | --- |
| `repair_plan` | `day_utc` | 4 |
| `corrected_daily` | `day_utc` | 6 |

### Submission

Use the DuckDB development path for this example. Complete `elt/main.tf`, apply it, sync the listed Airbyte streams one at a time and wait for success. Read `_airbyte_data` JSON in `landing._airbyte_raw_<stream>`. Use `/duckdb/warehouse.duckdb` with profile `elt_environment` and output schema `elt_models`. Keep `dbt_project.yml`, `models/sources.yml` and model SQL in the same `elt/` project. Run `dbt run --profiles-dir /workspace` from `/workspace/elt`. The harness owns `profiles.yml` and collects the project and connection identifiers.

## 2. Author the task

Source candidate · [Arimancy/bts-flights-weather](https://huggingface.co/datasets/Arimancy/bts-flights-weather)

Group flights by UTC day. Generate distinct requested dates and a synthetic partition ledger with complete, failed and missing days. The counts in successful partitions can also be stale. Record the repository revision, exact object paths, extraction code, key selection and digest of each output. Treat these columns as a proposed projection. Verify the source schema and allowed use before expansion. The base checkout has five intake pools. Add a reviewed adapter for these rows or begin with a synthetic test fixture.

**Source preparation.** Use the [loader guide](adding-a-data-loader.md) and [inventory](data-sources.md) for `BTS`. Example files at [b6888c82](https://huggingface.co/datasets/Arimancy/bts-flights-weather/tree/b6888c82f0036d6927687f8fabe492af11e3d49f) include [part-0.parquet](https://huggingface.co/datasets/Arimancy/bts-flights-weather/blob/b6888c82f0036d6927687f8fabe492af11e3d49f/flights_weather/year%3D2025/part-0.parquet). The job history and failed partitions are simulated.

[Recipe design](10-task-recipe-generation.md) · [Difficulty criteria](11-difficulty-scoring.md) · [Mutation tests](12-mutation-generation.md) · [Stage verification](16-verifier-architecture.md)

### Private design record

The following YAML is proposed authoring metadata for an implementation issue. The existing CLI does not accept it as a five-source intake manifest.

```yaml
recipe_id: selective_backfill_v1
task_id: bts_daily_backfill
objective: recover
starter: provider
evaluation: repair_plan
scoring:
  stages: [plan, correctness]
required_marts:
- repair_plan
- corrected_daily
source: Arimancy/bts-flights-weather
```

### Implementation sequence

1. **Construct the requested scope.** Select UTC dates from the departure panel. Include gaps and a day with no flights. Hold out one healthy day between damaged days. Independently derive source totals and generate an operational ledger containing missing, failed, stale and complete partitions.
2. **Choose a unique reason.** Use the requested dates as the key set. Missing ledger entry takes precedence, followed by explicit failure and then count mismatch. Complete, matching days never appear in the plan. An empty source day is a real date with a count of zero.
3. **Generate the two reports.** Use the dependency pattern in `generation/upstream_baseline.py`. Build the corrected report first. Classify only requested dates against it and number the damaged ones after filtering. Store run order as a column so physical row order cannot affect the score.
4. **Verify independently.** Construct a dictionary of counts from the flights and a status map from the ledger. Iterate requested dates in sorted order. Emit every corrected total and append only needed repair actions. Keep a second assertion on the exact set of dates omitted from the plan.
5. **Instrument a follow-up.** Use a disposable partition store and a trusted plan executor. Record an append-only trace of attempted and committed writes. Interrupt after a commit but before acknowledgement. Reopen the same store and replay the same request, then recompute checksums for healthy and out-of-scope partitions.

### Repository changes

Work from `src/elt_taskgen/` in this repository. Existing files are linked at the reviewed revision.

- Define typed tables, keys, relationships, backend assignments and output models in a validated [`TaskIR`](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/models.py). Record the source identity and allowlist separately. Use `bts_daily_backfill` only as the example ID. Give distinct accepted instances reproducible IDs.
- Add `selective_backfill_v1` to the [opt-in training registry](10-task-recipe-generation.md) and define a typed eligibility check following [recipe assignment](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_assignment.py). Reject incomplete schemas before SQL generation.
- Implement the operation plan, mutation builder and distinguishing examples alongside [the recipe families](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_admission.py). This example needs multiple outputs. The standard family helper appends a single mart. Build or extend the complete ordered mart list together, validate dependencies and test that each defect changes a graded output. Avoid extra unrelated default marts.
- Rebuild the [reference solution](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/solution.py), regenerate the public specification and [freeze expected results](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/gold.py) after finalizing the plans. Export through [the combined exporter](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/export/eltbench.py) and verify the installed public files.

### Additional execution requirements

Start with the [live executor](16-verifier-architecture.md#execution-contracts-for-the-two-live-pilots) that consumes the mart rows through a fixed API. To evaluate agent-authored Airflow DAGs, add a separate isolated Python artifact collector, pinned scheduler and run-history verifier. An agent running the current SQL-only planning task cannot demonstrate that a DAG was repaired.

## 3. Verify the business logic locally

This self-contained example uses typed DuckDB tables. The SQL runs on the author side after extraction. The submitted dbt project must parse the actual raw fields. Keep generated gold, oracle SQL, answer keys and evaluation fixtures out of the agent workspace.

### Typed fixture and reference

```sql
CREATE TABLE requested_days (day_utc DATE PRIMARY KEY);
INSERT INTO requested_days VALUES
  ('2025-01-07'), ('2025-01-02'), ('2025-01-05'),
  ('2025-01-01'), ('2025-01-04'), ('2025-01-06');

CREATE TABLE daily_status (
  day_utc DATE PRIMARY KEY, state VARCHAR NOT NULL, published_count INTEGER NOT NULL
);
INSERT INTO daily_status VALUES
  ('2025-01-01', 'failed', 1),
  ('2025-01-02', 'complete', 1),
  ('2025-01-03', 'failed', 0),
  ('2025-01-04', 'complete', 1),
  ('2025-01-06', 'failed', 4),
  ('2025-01-07', 'complete', 0);

CREATE TABLE departures (flight_id VARCHAR PRIMARY KEY, day_utc DATE NOT NULL);
INSERT INTO departures VALUES
  ('A', '2025-01-01'), ('B', '2025-01-02'),
  ('C', '2025-01-03'), ('D', '2025-01-04'),
  ('E', '2025-01-04'), ('F', '2025-01-06');

CREATE VIEW corrected_daily AS
SELECT d.day_utc, count(f.flight_id) AS flight_count
FROM requested_days d
LEFT JOIN departures f ON f.day_utc = d.day_utc
GROUP BY d.day_utc;

CREATE VIEW repair_plan AS
WITH classified AS (
  SELECT d.day_utc,
         CASE
           WHEN s.day_utc IS NULL THEN 'missing'
           WHEN s.state = 'failed' THEN 'failed'
           WHEN s.published_count <> d.flight_count THEN 'stale'
         END AS reason
  FROM corrected_daily d
  LEFT JOIN daily_status s ON s.day_utc = d.day_utc
)
SELECT day_utc, reason, row_number() OVER (ORDER BY day_utc) AS run_order
FROM classified
WHERE reason IS NOT NULL;
```

### Expected rows

The comparison uses column order and full row multiplicity. JSON `null` represents SQL NULL. An empty string is a value.

```json
{
  "repair_plan": {
    "columns": ["day_utc", "reason", "run_order"],
    "rows": [
      ["2025-01-01", "failed", 1],
      ["2025-01-04", "stale", 2],
      ["2025-01-05", "missing", 3],
      ["2025-01-06", "failed", 4]
    ]
  },
  "corrected_daily": {
    "columns": ["day_utc", "flight_count"],
    "rows": [
      ["2025-01-01", 1],
      ["2025-01-02", 1],
      ["2025-01-04", 2],
      ["2025-01-05", 0],
      ["2025-01-06", 1],
      ["2025-01-07", 0]
    ]
  }
}
```

### Run this check

From the repository root, run the following after reviewing the SQL above. It exercises the inline example in memory using the locked dependencies. It does not launch Airbyte or dbt.

```bash
uv sync --frozen
.venv/bin/python - docs/training_tasks/06-orchestration-recovery.md <<'PY'
from collections import Counter
import datetime, decimal, json, re, sys
from pathlib import Path
import duckdb
text = Path(sys.argv[1]).read_text(encoding="utf-8")
def section(start, language):
    tail = text.split(start, 1)[1]
    return tail.split("```" + language + "\n", 1)[1].split("\n```", 1)[0]
def scalar(value):
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return float(value)
    return value
gold = json.loads(section("### Expected rows", "json"))
with duckdb.connect(":memory:") as db:
    db.execute(section("### Typed fixture and reference", "sql"))
    for name, table in gold.items():
        assert re.fullmatch(r"[a-z_][a-z_0-9]*", name)
        result = db.execute('SELECT * FROM "' + name + '"')
        assert [c[0] for c in result.description] == table["columns"], name
        actual = Counter(tuple(map(scalar, r)) for r in result.fetchall())
        assert actual == Counter(map(tuple, table["rows"])), name
        print(name, sum(actual.values()), "rows passed")
PY
```

## 4. Build the evaluator

**Development.** Show one failed day with the right count, a complete day with the wrong count and one requested day with no flights or status.

Use four independently generated hidden populations. The cases below describe behaviors to cover. Generate fresh values and keep actual held-out inputs private.

| Population | Construction | Required observation |
| --- | --- | --- |
| primary | Place a healthy date between a missing date and a failed date with matching counts. | Only the two defective dates enter the plan. The daily report still contains all three dates. |
| resampled | Shift the calendar and remove a date from the request while keeping its status and flights. | Exclude the omitted day from both reports and restart the plan at position 1. |
| counterfactual | Create an all-healthy request including a complete, empty day with published count zero. | The plan has zero rows and retains its required columns. The daily report includes the empty day. |
| stress | Use 365 requested days with one busy hub date, sparse gaps in published status and several failed days with stale counts. | Require one total per requested date, failure precedence and consecutive positions ordered by repair date. |

### Mistakes the grader must catch

| Deliberate error | What changes on the example or controlled variant |
| --- | --- |
| Use COUNT(*) after the outer join. | January 5 and 7 each get one phantom flight. January 7 is incorrectly scheduled as stale. |
| Schedule only count mismatches. | January 1 is skipped despite its failed state and matching count. |
| Check count mismatch before failed state. | January 6 is labeled stale instead of failed. |
| Fill every date between the minimum and maximum requested dates. | January 3 enters both reports even though it was never requested. |
| Assign run_order before filtering healthy partitions. | January 4 receives position 3 instead of 2. |

For each required error, execute the incorrect implementation and confirm that the intended check rejects it. Regenerate indistinguishable fixtures. Compilation failures alone do not prove semantic discrimination.

### Reward and release criteria

**Training reward** = `(plan + correctness) / 2`. Use the [binary stage rules](README.md#binary-stage-rewards). Each stage must pass every applicable hidden check to earn 1.

| Stage | Earns 1 when |
| --- | --- |
| `plan` | `repair_plan` lists exactly the requested damaged days with the right reason and run order. An all-healthy request returns an empty plan. |
| `correctness` | `corrected_daily` matches all requested days and counts, including zero-flight days. No unrequested date appears. |

**Example.** The agent computes every daily total correctly but schedules one healthy day. The plan fails and correctness passes, so the reward is **½**.

Record `plan_pass` only when both reports pass. No partition writes are required for this planning ticket.

**Live recovery variant.** Declare `[recovery, correctness, isolation]` in a separate execution task. Use `(recovery + correctness + isolation) / 3`. Collect scheduler events, partition checksums and write history.

| Stage | Earns 1 when |
| --- | --- |
| `recovery` | All required jobs finish in dependency order, including after interruption, restart and retry. |
| `correctness` | Every required partition exists with the expected persisted contents after recovery and repeat execution. |
| `isolation` | Healthy and out-of-scope partitions retain their original contents and have no writes. |

Correctly restoring all damaged partitions while rewriting a healthy one earns **⅔**. Reserve `recovery_pass` for all three live stages passing.

### Acceptance tests to add

Create `tests/test_bts_daily_backfill.py` for the generator. For runtime changes, add corresponding integration tests in ELT-Environment. These are planned tests.

- [ ] A failed partition needs repair even with the correct count. A missing day with no flights also needs a partition.
- [ ] A healthy gap is excluded. Dates outside the request never enter either output. An all-healthy request produces an empty plan.
- [ ] In the execution version, repeated recovery converges, and healthy partition content and write history remain unchanged.
- [ ] The fixture and independent expected rows above agree. Repeated generation with the same seed preserves IDs and answers.
- [ ] The trusted submission passes every required hidden check. The incomplete loader fails EL. No private files appear in the solver workspace.
- [ ] Assign related sources, sibling tasks and equivalent implementations to a single split. Check overlap against held-out benchmarks before release.

## 5. Expand the family

Start with one missing partition. Add noncontiguous date ranges, competing failure reasons and an all-healthy case. A later run can introduce interruption between commit and acknowledgement.

| Variant | Change to the public contract | Shortcut to reject |
| --- | --- | --- |
| Dependency-aware replay | Supply an acyclic dependency table and require eligible predecessors to finish first. Break ties by earliest date. | Ordering by calendar date alone. |
| Interrupted backfill | Execute a repair, interrupt a write and resume. Preserve the checksums of all healthy partitions. | Overwriting the entire interval or duplicating writes on resume. |
| Bounded backfill | Provide a row budget and a priority per partition. Pick the highest-priority jobs that fit, breaking ties by date. | Scheduling all missing days regardless of budget. |
