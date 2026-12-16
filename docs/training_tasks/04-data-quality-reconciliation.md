# 04 · Data quality and reconciliation

[All eight guides](README.md) · **10 of 100 proposed tasks** · Example `off_load_quality`

Test whether the agent separates physical intake completeness from the validity of individual records. A batch can reconcile on row count while still containing duplicate or missing codes.

**Completion rule.** Require both the per-row decision and the independently computed control balance. An honest discrepancy in the business data is a valid output.

This is a build specification. The DuckDB example is executable on synthetic records. The named recipe and task below are proposed additions. Keep this guide on the author side. Its answer and fixture are public examples, so exclude them from the actual evaluation split.

## 1. What the agent receives

Give the agent one installed development workspace, a short launch instruction and one editable `elt/` project. The agent receives the provider declaration in `elt/main.tf`. It creates the dbt project, source declarations and models.

### Launch instruction

> Work in /workspace. Read documentation/README.md, config.yaml, schemas/ and data_model.yaml. Make changes under elt/ only. Preserve the supplied Terraform provider block. Configure Airbyte and sync all listed streams. Create a dbt project in elt/ using profile elt_environment. Run dbt and verify every required table. Leave one runnable Terraform and dbt project in elt/.

### Ticket in `documentation/README.md`

> The received row count sometimes agrees with the control report even though duplicated records were loaded. Publish a row-level disposition and a reconciliation report. Account for every delivered row and every declared batch.

### Source contract

| Stream | Staged as | Grain and constraints |
| --- | --- | --- |
| `controls` | PostgreSQL | One row per expected batch, including empty batches. Every delivery has a control. |
| `deliveries` | Flat file (CSV) | One row per received record. The pair of batch ID and row number is unique. |

Expose development rows through the configured backends. Install `config.yaml` with attempt-scoped settings, the standard connector guides, job-status helper and dbt profile. Each `schemas/<stream>.csv` uses the header `column_name,column_description`. All fields are non-null unless marked nullable. Timestamps use UTC.

**`schemas/controls.csv`**

```csv
column_name,column_description
batch_id,Text. Unique batch.
expected_rows,"Integer. Expected count of received rows, before validation."
```

**`schemas/deliveries.csv`**

```csv
column_name,column_description
batch_id,Text. Batch in controls.
row_no,"Integer. Original, stable row number within batch."
product_code,"Text, nullable. Leading zeros are significant."
```

### Output contract in `data_model.yaml`

```yaml
models:
- name: row_disposition
  description: One row per received record.
  columns:
  - name: batch_id
    description: Delivery batch.
  - name: row_no
    description: Original row number.
  - name: status
    description: Use missing for NULL or an empty code after trimming surrounding spaces. Otherwise use accepted
      for the smallest row number for that trimmed code in the batch and duplicate for all later occurrences.
      Compare codes as case-sensitive text.
- name: batch_balance
  description: One row per control batch, including those with no deliveries.
  columns:
  - name: batch_id
    description: Batch identifier.
  - name: received
    description: Number of received rows.
  - name: accepted
    description: Count of accepted records.
  - name: rejected
    description: Count of missing or duplicate records.
  - name: difference
    description: Received rows minus expected rows. Use zero for any absent count before subtraction.
```

| Target model | Comparison key | Rows in the example |
| --- | --- | --- |
| `row_disposition` | `batch_id`, `row_no` | 8 |
| `batch_balance` | `batch_id` | 3 |

### Submission

Use the DuckDB development path for this example. Complete `elt/main.tf`, apply it, sync the listed Airbyte streams one at a time and wait for success. Read `_airbyte_data` JSON in `landing._airbyte_raw_<stream>`. Use `/duckdb/warehouse.duckdb` with profile `elt_environment` and output schema `elt_models`. Keep `dbt_project.yml`, `models/sources.yml` and model SQL in the same `elt/` project. Run `dbt run --profiles-dir /workspace` from `/workspace/elt`. The harness owns `profiles.yml` and collects the project and connection identifiers.

## 2. Author the task

Source candidate · [openfoodfacts/product-database](https://huggingface.co/datasets/openfoodfacts/product-database)

Use source product codes as text. Construct replayable batch IDs, row IDs and an independent control feed. Document which missing codes, retries and control variances were simulated. Record the repository revision, exact object paths, extraction code, key selection and digest of each output. Treat these columns as a proposed projection. Verify the source schema and allowed use before expansion. The base checkout has five intake pools. Add a reviewed adapter for these rows or begin with a synthetic test fixture.

**Source preparation.** Use the [loader guide](adding-a-data-loader.md) and [inventory](data-sources.md) for `OFF`. Example files at [b1672718](https://huggingface.co/datasets/openfoodfacts/product-database/tree/b16727180f905e07ba7d828081d402c5f856b77c) include [food.parquet](https://huggingface.co/datasets/openfoodfacts/product-database/blob/b16727180f905e07ba7d828081d402c5f856b77c/food.parquet).

[Recipe design](10-task-recipe-generation.md) · [Difficulty criteria](11-difficulty-scoring.md) · [Mutation tests](12-mutation-generation.md) · [Stage verification](16-verifier-architecture.md)

### Private design record

The following YAML is proposed authoring metadata for an implementation issue. The existing CLI does not accept it as a five-source intake manifest.

```yaml
recipe_id: delivery_controls_v1
task_id: off_load_quality
objective: reconcile
starter: provider
evaluation: combined
scoring:
  stages: [detection, reconciliation]
required_marts:
- row_disposition
- batch_balance
source: openfoodfacts/product-database
```

### Implementation sequence

1. **Freeze controls.** Select textual product codes. Create stable batch and row numbers before disturbing the feed. Build independent expected counts from the original delivery manifest. Only then inject missing codes, duplicate substitutions, omissions or additional rows. Record mutations privately.
2. **Preserve the observed load.** Stage every received record, including invalid ones. The EL row-count oracle is the actual number delivered to the backend after injection. The business control total belongs in the input table and may differ. Using it as the EL oracle makes correctly loaded discrepancies impossible to pass.
3. **Define deterministic row identity.** Require a unique batch and row number pair and one control per batch. Every delivery needs a control. Preserve leading zeros, case and whitespace until the specified normalization step. Count duplicates by trimmed code within a batch.
4. **Build separate references.** Use `generation/scenario_financial.py` for its reconciliation pattern. In a second implementation, scan each batch in original row-number order with a fresh set of seen codes. Count missing and repeated records independently, then iterate over controls to include empty batches.
5. **Check negative controls.** Replace an accepted record with a repeat without changing the received total. The affected row disposition and accepted count must change. Test shifting row order while keeping row numbers fixed. The result must stay identical.

### Repository changes

Work from `src/elt_taskgen/` in this repository. Existing files are linked at the reviewed revision.

- Define typed tables, keys, relationships, backend assignments and output models in a validated [`TaskIR`](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/models.py). Record the source identity and allowlist separately. Use `off_load_quality` only as the example ID. Give distinct accepted instances reproducible IDs.
- Add `delivery_controls_v1` to the [opt-in training registry](10-task-recipe-generation.md) and define a typed eligibility check following [recipe assignment](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_assignment.py). Reject incomplete schemas before SQL generation.
- Implement the operation plan, mutation builder and distinguishing examples alongside [the recipe families](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_admission.py). This example needs multiple outputs. The standard family helper appends a single mart. Build or extend the complete ordered mart list together, validate dependencies and test that each defect changes a graded output. Avoid extra unrelated default marts.
- Rebuild the [reference solution](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/solution.py), regenerate the public specification and [freeze expected results](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/gold.py) after finalizing the plans. Export through [the combined exporter](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/export/eltbench.py) and verify the installed public files.

### Additional execution requirements

Generate quarantine, reconciliation and anomaly-classification variants by changing the public disposition rules. If the objective becomes writing executable dbt tests, add a grader that runs them on both clean and perturbed inputs. Static disposition tables do not measure test effectiveness.

## 3. Verify the business logic locally

This self-contained example uses typed DuckDB tables. The SQL runs on the author side after extraction. The submitted dbt project must parse the actual raw fields. Keep generated gold, oracle SQL, answer keys and evaluation fixtures out of the agent workspace.

### Typed fixture and reference

```sql
CREATE TABLE controls (
    batch_id VARCHAR PRIMARY KEY,
    expected_rows INTEGER NOT NULL
);
CREATE TABLE deliveries (
    batch_id VARCHAR REFERENCES controls(batch_id),
    row_no INTEGER,
    product_code VARCHAR,
    PRIMARY KEY (batch_id, row_no)
);
INSERT INTO controls VALUES ('A', 4), ('B', 5), ('C', 3);
INSERT INTO deliveries VALUES
    ('A', 3, ' 007 '), ('A', 1, '007'), ('A', 2, '7'), ('A', 4, '   '),
    ('C', 1, '007'), ('C', 2, 'ABC'), ('C', 3, 'abc'), ('C', 4, NULL);

CREATE VIEW row_disposition AS
WITH normalized AS (
    SELECT batch_id, row_no, NULLIF(TRIM(product_code), '') AS code
    FROM deliveries
)
SELECT batch_id, row_no,
       CASE
           WHEN code IS NULL THEN 'missing'
           WHEN row_no = MIN(row_no) OVER (PARTITION BY batch_id, code)
               THEN 'accepted'
           ELSE 'duplicate'
       END AS status
FROM normalized;

CREATE VIEW batch_balance AS
SELECT c.batch_id,
       COUNT(d.row_no) AS received,
       COUNT(*) FILTER (WHERE d.status = 'accepted') AS accepted,
       COUNT(*) FILTER (WHERE d.status IN ('missing', 'duplicate')) AS rejected,
       COUNT(d.row_no) - c.expected_rows AS difference
FROM controls c
LEFT JOIN row_disposition d ON d.batch_id = c.batch_id
GROUP BY c.batch_id, c.expected_rows;
```

### Expected rows

The comparison uses column order and full row multiplicity. JSON `null` represents SQL NULL. An empty string is a value.

```json
{
  "row_disposition": {
    "columns": ["batch_id", "row_no", "status"],
    "rows": [
      ["A", 1, "accepted"],
      ["A", 2, "accepted"],
      ["A", 3, "duplicate"],
      ["A", 4, "missing"],
      ["C", 1, "accepted"],
      ["C", 2, "accepted"],
      ["C", 3, "accepted"],
      ["C", 4, "missing"]
    ]
  },
  "batch_balance": {
    "columns": ["batch_id", "received", "accepted", "rejected", "difference"],
    "rows": [
      ["A", 4, 2, 2, 0],
      ["B", 0, 0, 0, -5],
      ["C", 4, 3, 1, 1]
    ]
  }
}
```

### Run this check

From the repository root, run the following after reviewing the SQL above. It exercises the inline example in memory using the locked dependencies. It does not launch Airbyte or dbt.

```bash
uv sync --frozen
.venv/bin/python - docs/training_tasks/04-data-quality-reconciliation.md <<'PY'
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

**Development.** One batch contains codes 007, 7, a repeated 007 and a blank code. A second batch has only its control record.

Use four independently generated hidden populations. The cases below describe behaviors to cover. Generate fresh values and keep actual held-out inputs private.

| Population | Construction | Required observation |
| --- | --- | --- |
| primary | Include a complete delivery, an underdelivery and an overdelivery. Place a missing code in each. | The differences are zero, negative and positive respectively. Each missing code is rejected but still received. |
| resampled | Choose fresh batch keys, reuse a code across two batches and shuffle each delivery while retaining row numbers. | Each batch independently accepts its earliest occurrence by row number. Every status is stable under shuffling. |
| counterfactual | Replace one valid code with another delivered code padded with spaces. Keep the control and received counts equal. Add a control with no rows. | The substituted batch has zero difference and one duplicate. The empty batch has zero received and a difference equal to the negative expected count. |
| stress | Deliver 999 copies of one code and one NULL in a single batch. Give a second batch only blank codes. | The first batch has one accepted and 999 rejected. The second has zero accepted and all rows marked missing. |

### Mistakes the grader must catch

| Deliberate error | What changes on the example or controlled variant |
| --- | --- |
| Skip code trimming. | A row 3 and row 4 are incorrectly accepted. A reports four accepted and zero rejected. |
| Choose the largest row number per code. | A row 3 wins over row 1. All batch totals remain unchanged, so the row-level check is essential. |
| Lowercase codes before matching. | C row 3 is rejected as a duplicate of row 2. The accepted count falls from three to two. |
| Use COUNT(*) for received after the left join. | B reports one received and a difference of −4 despite having no deliveries. |
| Subtract expected rows from accepted rows. | A reports −2 instead of 0 and C reports 0 instead of +1. |

For each required error, execute the incorrect implementation and confirm that the intended check rejects it. Regenerate indistinguishable fixtures. Compilation failures alone do not prove semantic discrimination.

### Reward and release criteria

**Training reward** = `(detection + reconciliation) / 2`. Use the [binary stage rules](README.md#binary-stage-rewards). Each stage must pass every applicable hidden check to earn 1.

| Stage | Earns 1 when |
| --- | --- |
| `detection` | `row_disposition` classifies every delivered row exactly once with the expected status. It identifies the correct first occurrence and flags no valid rows. |
| `reconciliation` | `batch_balance` matches independently computed controls for every batch, including empty batches. Accepted plus rejected equals received, and difference equals received minus expected. |

**Example.** Keeping the last duplicate can leave the batch counts correct while marking the wrong record as accepted. Detection fails and reconciliation passes, so the reward is **½**.

**Cleanup variant.** This ticket requests reports only. If a different ticket requires fixes, declare `[detection, remediation]`. Remediation earns 1 only when every required correction or quarantine is correct, all valid records are preserved and every input is accounted for. A detection-only ticket uses `[detection]` and scores 0 or 1.

### Acceptance tests to add

Create `tests/test_off_load_quality.py` for the generator. For runtime changes, add corresponding integration tests in ELT-Environment. These are planned tests.

- [ ] A batch with no deliveries still reports the negative expected count as its difference.
- [ ] 007 and 7 remain distinct. A repeated code in a new batch is eligible again.
- [ ] Every received record is classified once. Accepted plus rejected equals received, even when the control total differs.
- [ ] The fixture and independent expected rows above agree. Repeated generation with the same seed preserves IDs and answers.
- [ ] The trusted submission passes every required hidden check. The incomplete loader fails EL. No private files appear in the solver workspace.
- [ ] Assign related sources, sibling tasks and equivalent implementations to a single split. Check overlap against held-out benchmarks before release.

## 5. Expand the family

Start with missing and duplicate codes. Next preserve the observed count while corrupting composition. Finally combine overdelivery, underdelivery and control-only batches.

| Variant | Change to the public contract | Shortcut to reject |
| --- | --- | --- |
| Retry reconciliation | Add an attempt ID and compare the latest complete attempt with the batch control. | Combining all attempts into one receipt. |
| Quantity controls | Add a signed units column and report discrepancies for both records and units. | Using row-count parity as proof of unit parity. |
| Source-specific codes | Add a supplier key and resolve duplicates within each supplier and batch. | Removing a supplier’s valid record when another supplier uses the same code. |
