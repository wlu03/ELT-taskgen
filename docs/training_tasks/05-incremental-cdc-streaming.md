# 05 · Incremental loading, CDC and streaming

[All eight guides](README.md) · **10 of 100 proposed tasks** · Example `off_product_changes`

Teach ordering, replay and tombstone semantics from a complete log first. Test durable incremental execution separately once a runner can retain state between batches.

**Completion rule.** The first release grades historical state at each delivery boundary. A live CDC label additionally requires replaying each batch against the previous state.

This is a build specification. The DuckDB example is executable on synthetic records. The named recipe and task below are proposed additions. Keep this guide on the author side. Its answer and fixture are public examples, so exclude them from the actual evaluation split.

## 1. What the agent receives

Give the agent one installed development workspace, a short launch instruction and one editable `elt/` project. The agent receives the provider declaration in `elt/main.tf`. It creates the dbt project, source declarations and models.

### Launch instruction

> Work in /workspace. Read documentation/README.md, config.yaml, schemas/ and data_model.yaml. Make changes under elt/ only. Preserve the supplied Terraform provider block. Configure Airbyte and sync all listed streams. Create a dbt project in elt/ using profile elt_environment. Run dbt and verify every required table. Leave one runnable Terraform and dbt project in elt/.

### Ticket in `documentation/README.md`

> Some updates share a timestamp. Others arrive a batch late. Reconstruct the catalog at the end of every delivery, retaining deletions for audit. Show which event determined each reported state.

### Source contract

| Stream | Staged as | Grain and constraints |
| --- | --- | --- |
| `batches` | PostgreSQL | One row per delivery, including deliveries with no changes. |
| `product_changes` | Flat file (CSV) | One row per delivery of a change. Retries repeat the logical ID and payload. The receipt batch may differ. |

Expose development rows through the configured backends. Install `config.yaml` with attempt-scoped settings, the standard connector guides, job-status helper and dbt profile. Each `schemas/<stream>.csv` uses the header `column_name,column_description`. All fields are non-null unless marked nullable. Timestamps use UTC.

**`schemas/batches.csv`**

```csv
column_name,column_description
batch_no,Integer. Unique increasing receipt sequence.
```

**`schemas/product_changes.csv`**

```csv
column_name,column_description
batch_no,Integer. Receipt batch in batches.
product_code,Text. Stable product identifier.
event_id,Integer. Unique logical change ID. Retries use the same ID.
changed_utc,Timestamp. UTC effective time.
operation,Text. Either upsert or delete.
grade,"Text, nullable. Complete grade value for an upsert. NULL on a delete."
```

### Output contract in `data_model.yaml`

```yaml
models:
- name: catalog_at_batch
  description: One row per batch and product seen through that batch, including deleted products. Include empty
    delivery batches for all previously seen products.
  columns:
  - name: batch_no
    description: Delivery being reported.
  - name: product_code
    description: Product identifier, kept as text.
  - name: winning_event_id
    description: Among changes received through this batch for the product, select greatest changed_utc and then
      greatest numeric event_id. Repeated delivery of an event has no additional effect.
  - name: is_deleted
    description: Integer 1 if the winning event is a delete, otherwise 0.
  - name: grade
    description: Winning grade, including NULL. Return NULL on a delete.
```

| Target model | Comparison key | Rows in the example |
| --- | --- | --- |
| `catalog_at_batch` | `batch_no`, `product_code` | 10 |

### Submission

Use the DuckDB development path for this example. Complete `elt/main.tf`, apply it, sync the listed Airbyte streams one at a time and wait for success. Read `_airbyte_data` JSON in `landing._airbyte_raw_<stream>`. Use `/duckdb/warehouse.duckdb` with profile `elt_environment` and output schema `elt_models`. Keep `dbt_project.yml`, `models/sources.yml` and model SQL in the same `elt/` project. Run `dbt run --profiles-dir /workspace` from `/workspace/elt`. The harness owns `profiles.yml` and collects the project and connection identifiers.

## 2. Author the task

Source candidate · [openfoodfacts/product-database](https://huggingface.co/datasets/openfoodfacts/product-database)

Use reviewed product identifiers as anchors. Generate ordered change batches, logical event IDs, explicit deletes, and retries. A static product snapshot cannot supply the change history on its own. Record the repository revision, exact object paths, extraction code, key selection and digest of each output. Treat these columns as a proposed projection. Verify the source schema and allowed use before expansion. The base checkout has five intake pools. Add a reviewed adapter for these rows or begin with a synthetic test fixture.

**Source preparation.** Use the [loader guide](adding-a-data-loader.md) and [inventory](data-sources.md) for `OFF`. Example files at [b1672718](https://huggingface.co/datasets/openfoodfacts/product-database/tree/b16727180f905e07ba7d828081d402c5f856b77c) include [food.parquet](https://huggingface.co/datasets/openfoodfacts/product-database/blob/b16727180f905e07ba7d828081d402c5f856b77c/food.parquet). Generate the changes explicitly. A single product snapshot supplies no delivery order.

[Recipe design](10-task-recipe-generation.md) · [Difficulty criteria](11-difficulty-scoring.md) · [Mutation tests](12-mutation-generation.md) · [Stage verification](16-verifier-architecture.md)

### Private design record

The following YAML is proposed authoring metadata for an implementation issue. The existing CLI does not accept it as a five-source intake manifest.

```yaml
recipe_id: catalog_at_batch_v1
task_id: off_product_changes
objective: reconstruct
starter: provider
evaluation: history_snapshot
scoring:
  stages: [state]
required_marts:
- catalog_at_batch
source: openfoodfacts/product-database
```

### Implementation sequence

1. **Build a change ledger.** Use stable product codes. Generate an explicit batch registry, unique logical event IDs, effective times and payloads from a recorded seed. Make retries repeat identical payloads. Reject input with conflicting payloads under one logical ID. A NULL upsert grade is distinct from a tombstone.
2. **Separate time axes.** The receipt sequence defines visibility. Effective time and numeric event ID determine which visible event wins. A later receipt cannot alter an earlier snapshot. An empty batch still produces a state for every product seen to date.
3. **Generate the historical mart.** Use `generation/advanced_plan.py` for time-aware comparisons. Build batch boundaries and qualify visible events per product. Require one row per seen key at each boundary. The small example uses a prefix join. Bound amplification before scaling and use validity intervals for larger histories.
4. **Implement an independent incremental oracle.** Maintain a map from product code to its winning event. For each delivery validate repeated IDs, compare the effective-time and numeric-ID tuple, then snapshot the map. Keep deleted keys so stale changes cannot resurrect them. Compare the resulting state after each prefix.
5. **Add a separate live mode.** Start a fresh warehouse for each population. For each receipt, expose only that batch and persisted earlier state. Run the same candidate, record outputs and cursor, then repeat selected deliveries. Keep the current full-refresh path unchanged for history tasks. Version the execution and scoring policy for the new mode.

### Repository changes

Work from `src/elt_taskgen/` in this repository. Existing files are linked at the reviewed revision.

- Define typed tables, keys, relationships, backend assignments and output models in a validated [`TaskIR`](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/models.py). Record the source identity and allowlist separately. Use `off_product_changes` only as the example ID. Give distinct accepted instances reproducible IDs.
- Add `catalog_at_batch_v1` to the [opt-in training registry](10-task-recipe-generation.md) and define a typed eligibility check following [recipe assignment](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_assignment.py). Reject incomplete schemas before SQL generation.
- Implement the operation plan, mutation builder and distinguishing examples alongside [the recipe families](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_admission.py). Validate the exact target set. Keep supporting reports out of the declared stage list.
- Rebuild the [reference solution](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/solution.py), regenerate the public specification and [freeze expected results](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/gold.py) after finalizing the plans. Export through [the combined exporter](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/export/eltbench.py) and verify the installed public files.

### Additional execution requirements

For [live mode](16-verifier-architecture.md#execution-contracts-for-the-two-live-pilots) publish `catalog_current` with the same state columns except `batch_no`, adding `winning_changed_utc`. Publish `next_cursor` with a single `batch_no` integer. Specify a development command to advance a batch. Test an interrupted commit, a restart from the last committed cursor, a repeated delivery and an empty delivery. Compare before and after state plus the write log. Reject full rebuilds only when the ticket disallows them and the runtime can observe them. Issue no live-streaming score for the snapshot exercise.

## 3. Verify the business logic locally

This self-contained example uses typed DuckDB tables. The SQL runs on the author side after extraction. The submitted dbt project must parse the actual raw fields. Keep generated gold, oracle SQL, answer keys and evaluation fixtures out of the agent workspace.

### Typed fixture and reference

```sql
CREATE TABLE batches (batch_no INTEGER PRIMARY KEY);
INSERT INTO batches VALUES (1), (2), (3), (4), (5), (6);

CREATE TABLE product_changes (
  batch_no INTEGER NOT NULL REFERENCES batches(batch_no),
  product_code VARCHAR NOT NULL, event_id INTEGER NOT NULL,
  changed_utc TIMESTAMP NOT NULL, operation VARCHAR NOT NULL, grade VARCHAR
);
INSERT INTO product_changes VALUES
  (1, '007',  9, '2025-01-01 12:00:00', 'upsert', 'A'),
  (2, '007', 10, '2025-01-01 12:00:00', 'upsert', 'B'),
  (3, '007', 10, '2025-01-01 12:00:00', 'upsert', 'B'),
  (3, '007', 11, '2025-01-01 11:00:00', 'upsert', 'C'),
  (3, '7',   12, '2025-01-01 13:00:00', 'upsert', NULL),
  (4, '007', 13, '2025-01-02 10:00:00', 'delete', NULL),
  (6, '007', 14, '2025-01-03 12:00:00', 'upsert', 'D');

CREATE VIEW catalog_at_batch AS
WITH first_receipt AS (
  SELECT *
  FROM product_changes
  QUALIFY row_number() OVER (
    PARTITION BY event_id ORDER BY batch_no
  ) = 1
)
SELECT b.batch_no, c.product_code, c.event_id AS winning_event_id,
       CASE WHEN c.operation = 'delete' THEN 1 ELSE 0 END AS is_deleted,
       CASE WHEN c.operation = 'delete' THEN NULL ELSE c.grade END AS grade
FROM batches b
JOIN first_receipt c ON c.batch_no <= b.batch_no
QUALIFY row_number() OVER (
  PARTITION BY b.batch_no, c.product_code
  ORDER BY c.changed_utc DESC, c.event_id DESC
) = 1;
```

### Expected rows

The comparison uses column order and full row multiplicity. JSON `null` represents SQL NULL. An empty string is a value.

```json
{
  "catalog_at_batch": {
    "columns": ["batch_no", "product_code", "winning_event_id", "is_deleted", "grade"],
    "rows": [
      [1, "007", 9, 0, "A"],
      [2, "007", 10, 0, "B"],
      [3, "007", 10, 0, "B"],
      [3, "7", 12, 0, null],
      [4, "007", 13, 1, null],
      [4, "7", 12, 0, null],
      [5, "007", 13, 1, null],
      [5, "7", 12, 0, null],
      [6, "007", 14, 0, "D"],
      [6, "7", 12, 0, null]
    ]
  }
}
```

### Run this check

From the repository root, run the following after reviewing the SQL above. It exercises the inline example in memory using the locked dependencies. It does not launch Airbyte or dbt.

```bash
uv sync --frozen
.venv/bin/python - docs/training_tasks/05-incremental-cdc-streaming.md <<'PY'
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

**Development.** Batch 1 introduces a product. Batch 2 contains a change with the same timestamp and a larger event ID. Batch 3 repeats it and receives a stale update.

Use four independently generated hidden populations. The cases below describe behaviors to cover. Generate fresh values and keep actual held-out inputs private.

| Population | Construction | Required observation |
| --- | --- | --- |
| primary | Deliver two products in different batches, then delete and recreate one of them. | Compare every prefix with a replay oracle. A deleted row persists until a later winning upsert. |
| resampled | Replace the keys, shuffle input rows and delay one old event by two batches. | Preserve the first visible batch for each key and prefer effective time over arrival order. |
| counterfactual | Deliver IDs 99 and 100 at an identical effective time, retry 100, then insert an empty delivery. | ID 100 wins numerically. Retries and the empty batch preserve that winner. |
| stress | Use 100 batches and 200 products. Repeat one hot event 500 times with unchanged payload. | Expected rows equal the sum of distinct products seen through each batch. No retry may multiply a result. |

### Mistakes the grader must catch

| Deliberate error | What changes on the example or controlled variant |
| --- | --- |
| Compare event IDs as text for equal effective times. | Batch 2 keeps event 9 for 007 instead of event 10. |
| Rank by greatest event ID alone. | Batch 3 chooses stale event 11 and reports C for 007. |
| Derive the batch list from product_changes. | Both rows for empty batch 5 disappear. |
| Treat a NULL grade as a delete. | Product 7 is falsely marked deleted from batch 3 onward. |
| Keep only the latest delivery of each ID. | The retry in batch 3 erases the first receipt of event 10 from batch 2. |

For each required error, execute the incorrect implementation and confirm that the intended check rejects it. Regenerate indistinguishable fixtures. Compilation failures alone do not prove semantic discrimination.

### Reward and release criteria

**Training reward** = `state`. Use the [binary stage rules](README.md#binary-stage-rewards). Each stage must pass every applicable hidden check to earn 1.

| Stage | Earns 1 when |
| --- | --- |
| `state` | `catalog_at_batch` matches the reference after every delivery, including the winning event, grade and deletion flag. Include late updates, duplicate deliveries and empty batches. |

**Example.** One wrong winning event in a single intermediate batch earns **0**, even if the final catalog is correct. Every batch correct earns **1**.

A full log rebuild is valid for this historical report. Record `history_pass` for this assignment.

**Live CDC variant.** Declare `[state, idempotency, recovery]` in a separate task with a persistent runner. Use `(state + idempotency + recovery) / 3`. Run each stage from a controlled starting state.

| Stage | Earns 1 when |
| --- | --- |
| `state` | Persisted product state matches the independent reference after each batch with future events withheld. |
| `idempotency` | Every repeated delivery preserves the expected state without duplicate effects. |
| `recovery` | Each interrupted run resumes from a valid checkpoint and converges to the intended state without lost or repeated changes. |

Correct state and safe retries with a failed restart earn **⅔**. Reserve `incremental_pass` for all three live stages passing. A snapshot alone cannot establish retry or recovery behavior.

### Acceptance tests to add

Create `tests/test_off_product_changes.py` for the generator. For runtime changes, add corresponding integration tests in ELT-Environment. These are planned tests.

- [ ] A tie between logical IDs 9 and 10 at the same time selects 10. A late event with an older effective time loses.
- [ ] An empty batch and an exact retry leave state unchanged. A stale update after a delete cannot resurrect the item.
- [ ] A later genuine upsert may restore an item. An upsert with NULL grade remains a live record.
- [ ] The fixture and independent expected rows above agree. Repeated generation with the same seed preserves IDs and answers.
- [ ] The trusted submission passes every required hidden check. The incomplete loader fails EL. No private files appear in the solver workspace.
- [ ] Assign related sources, sibling tasks and equivalent implementations to a single split. Check overlap against held-out benchmarks before release.

## 5. Expand the family

Start with ordered changes. Add equal timestamps, out-of-order arrivals and deletes. Reserve persistence failure, restart and cursor movement for live replay.

| Variant | Change to the public contract | Shortcut to reject |
| --- | --- | --- |
| Partial updates | Add a presence flag per field. An explicit NULL clears the grade and an absent grade preserves it. | Using COALESCE for every update. |
| Incremental merge | Publish only current state after each delivery. Replay the same batch twice on a persisted target and prohibit full rebuilds. | Recreating the full target at every checkpoint. |
| Event-time windows | Declare a ten-minute lateness allowance and a separate stream for changes arriving after closure. | Deciding the target window solely from receipt time. |
