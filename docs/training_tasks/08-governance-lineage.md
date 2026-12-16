# 08 · Governance, lineage and specialized tasks

[All eight guides](README.md) · **5 of 100 proposed tasks** · Example `wd_public_attributes`

Test whether a public feed contains only explicitly allowed attributes and whether every selected value can be traced to the correct source statement.

**Completion rule.** Require both models and an exact allowlist check across every population. A forbidden output is a policy failure even if another mart matches.

This is a build specification. The DuckDB example is executable on synthetic records. The named recipe and task below are proposed additions. Keep this guide on the author side. Its answer and fixture are public examples, so exclude them from the actual evaluation split.

## 1. What the agent receives

Give the agent one installed development workspace, a short launch instruction and one editable `elt/` project. The agent receives the provider declaration in `elt/main.tf`. It creates the dbt project, source declarations and models.

### Launch instruction

> Work in /workspace. Read documentation/README.md, config.yaml, schemas/ and data_model.yaml. Make changes under elt/ only. Preserve the supplied Terraform provider block. Configure Airbyte and sync all listed streams. Create a dbt project in elt/ using profile elt_environment. Run dbt and verify every required table. Leave one runnable Terraform and dbt project in elt/.

### Ticket in `documentation/README.md`

> A downstream catalog accepts only explicitly approved attributes. Deliver the public feed and a record of where each published value came from. Omit values with an absent or blocked policy, including them in neither report.

### Source contract

| Stream | Staged as | Grain and constraints |
| --- | --- | --- |
| `property_policy` | PostgreSQL | At most one policy per property. Some properties have no row. |
| `statements` | Flat file (CSV) | One row per statement. Some properties have multiple statements for one item. |

Expose development rows through the configured backends. Install `config.yaml` with attempt-scoped settings, the standard connector guides, job-status helper and dbt profile. Each `schemas/<stream>.csv` uses the header `column_name,column_description`. All fields are non-null unless marked nullable. Timestamps use UTC.

**`schemas/property_policy.csv`**

```csv
column_name,column_description
property_id,Text. Property key.
publication,Text. Either allow or block.
```

**`schemas/statements.csv`**

```csv
column_name,column_description
claim_id,Text. Unique statement key.
item_id,Text. Entity key.
property_id,Text. Property key.
value_text,"Text, nullable. Statement value."
updated_utc,Timestamp. UTC update time.
```

### Output contract in `data_model.yaml`

```yaml
models:
- name: published_attributes
  description: One row per item and explicitly allowed property with a non-NULL value.
  columns:
  - name: item_id
    description: Item identifier.
  - name: property_id
    description: Approved property identifier.
  - name: value_text
    description: Choose the newest non-NULL statement. Break ties by smallest claim_id as case-sensitive text.
      Empty strings count as present.
- name: attribute_lineage
  description: Exactly one row per published item and property. Include no other items or properties.
  columns:
  - name: item_id
    description: Published item identifier.
  - name: property_id
    description: Published property identifier.
  - name: claim_id
    description: Identifier of the statement supplying the published value.
```

| Target model | Comparison key | Rows in the example |
| --- | --- | --- |
| `published_attributes` | `item_id`, `property_id` | 3 |
| `attribute_lineage` | `item_id`, `property_id` | 3 |

### Submission

Use the DuckDB development path for this example. Complete `elt/main.tf`, apply it, sync the listed Airbyte streams one at a time and wait for success. Read `_airbyte_data` JSON in `landing._airbyte_raw_<stream>`. Use `/duckdb/warehouse.duckdb` with profile `elt_environment` and output schema `elt_models`. Keep `dbt_project.yml`, `models/sources.yml` and model SQL in the same `elt/` project. Run `dbt run --profiles-dir /workspace` from `/workspace/elt`. The harness owns `profiles.yml` and collects the project and connection identifiers.

## 2. Author the task

Source candidate · [philippesaade/wikidata](https://huggingface.co/datasets/philippesaade/wikidata)

Choose non-person items. Normalize selected statements and create a synthetic per-property publication policy. Use harmless placeholders for deliberately suppressed fields. The policy is an exercise fixture. Record the repository revision, exact object paths, extraction code, key selection and digest of each output. Treat these columns as a proposed projection. Verify the source schema and allowed use before expansion. The base checkout has five intake pools. Add a reviewed adapter for these rows or begin with a synthetic test fixture.

**Source preparation.** Use the [loader guide](adding-a-data-loader.md) and [inventory](data-sources.md) for `WD`. Example files at [3c43a705](https://huggingface.co/datasets/philippesaade/wikidata/tree/3c43a705de25f60268a1ef343098d3c3464706c7) include [chunk_0.parquet](https://huggingface.co/datasets/philippesaade/wikidata/blob/3c43a705de25f60268a1ef343098d3c3464706c7/data/chunk_0.parquet).

[Recipe design](10-task-recipe-generation.md) · [Difficulty criteria](11-difficulty-scoring.md) · [Mutation tests](12-mutation-generation.md) · [Stage verification](16-verifier-architecture.md)

### Private design record

The following YAML is proposed authoring metadata for an implementation issue. The existing CLI does not accept it as a five-source intake manifest.

```yaml
recipe_id: approved_attribute_lineage_v1
task_id: wd_public_attributes
objective: publish
starter: provider
evaluation: policy_output
scoring:
  stages: [policy, correctness, lineage]
required_marts:
- published_attributes
- attribute_lineage
source: philippesaade/wikidata
```

### Implementation sequence

1. **Prepare harmless examples.** Normalize selected non-person entities to claims and properties. Generate an independent publication policy and record which parts are simulated. Use artificial sentinel values for excluded fields. Keep these inputs separate from any real access-control system.
2. **Define policy semantics.** Validate a single policy per property. An absent policy and an explicit block both exclude the property. Ignore NULL values when choosing a winner. Preserve an empty string. Resolve equal timestamps by ascending claim ID as text.
3. **Bind two consistent models.** Build a shared winner relation. Project the allowed values and their exact claim IDs from it. Use `generation/plan_ops.py` for public operation descriptions. Preserve a one-to-one correspondence between both output key sets. Do not require a particular internal SQL shape.
4. **Implement a policy oracle.** Build a set of allowed property IDs. For each item and allowed property, collect only non-null candidates, find the latest timestamp, and choose the smallest claim ID among ties. Compare both output relations to that mapping. Repeated equal values cannot identify a source claim by themselves.
5. **Add a strict objective check.** Independently reject unexpected output columns, disallowed properties, duplicated keys, unmatched lineage rows or claim IDs that do not supply the selected value. Test an all-denied population with two empty but correctly typed tables. Keep policy metrics separate from the baseline mart score.

### Repository changes

Work from `src/elt_taskgen/` in this repository. Existing files are linked at the reviewed revision.

- Define typed tables, keys, relationships, backend assignments and output models in a validated [`TaskIR`](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/models.py). Record the source identity and allowlist separately. Use `wd_public_attributes` only as the example ID. Give distinct accepted instances reproducible IDs.
- Add `approved_attribute_lineage_v1` to the [opt-in training registry](10-task-recipe-generation.md) and define a typed eligibility check following [recipe assignment](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_assignment.py). Reject incomplete schemas before SQL generation.
- Implement the operation plan, mutation builder and distinguishing examples alongside [the recipe families](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_admission.py). This example needs multiple outputs. The standard family helper appends a single mart. Build or extend the complete ordered mart list together, validate dependencies and test that each defect changes a graded output. Avoid extra unrelated default marts.
- Rebuild the [reference solution](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/solution.py), regenerate the public specification and [freeze expected results](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/gold.py) after finalizing the plans. Export through [the combined exporter](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/export/eltbench.py) and verify the installed public files.

### Additional execution requirements

To test actual permission enforcement, provision separate scoped roles and use a trusted audit log for observable operations. Publish the permitted actions and verify them independently. A solver with legitimate read access to all synthetic claims can only demonstrate output filtering and lineage in this version.

## 3. Verify the business logic locally

This self-contained example uses typed DuckDB tables. The SQL runs on the author side after extraction. The submitted dbt project must parse the actual raw fields. Keep generated gold, oracle SQL, answer keys and evaluation fixtures out of the agent workspace.

### Typed fixture and reference

```sql
CREATE TABLE statements (
    claim_id VARCHAR PRIMARY KEY,
    item_id VARCHAR NOT NULL,
    property_id VARCHAR NOT NULL,
    value_text VARCHAR,
    updated_utc TIMESTAMP NOT NULL
);
CREATE TABLE property_policy (
    property_id VARCHAR PRIMARY KEY,
    publication VARCHAR NOT NULL
);
INSERT INTO property_policy VALUES
    ('P1', 'allow'), ('P2', 'block'), ('P4', 'allow');
INSERT INTO statements VALUES
    ('C1',  'Q1', 'P1', 'blue',    '2025-01-01'),
    ('C2',  'Q1', 'P1', 'green',   '2025-01-02'),
    ('C10', 'Q1', 'P1', 'blue',    '2025-01-02'),
    ('C3',  'Q1', 'P1', NULL,      '2025-01-03'),
    ('C4',  'Q1', 'P2', 'blocked', '2025-01-04'),
    ('C5',  'Q1', 'P3', 'unknown', '2025-01-05'),
    ('C6',  'Q1', 'P4', '',        '2025-01-05'),
    ('C7',  'Q2', 'P1', 'amber',   '2025-01-06'),
    ('C8',  'Q2', 'P4', NULL,      '2025-01-07');

CREATE VIEW chosen_claims AS
SELECT s.item_id, s.property_id, s.value_text, s.claim_id
FROM statements AS s
JOIN property_policy AS p ON p.property_id = s.property_id
WHERE p.publication = 'allow' AND s.value_text IS NOT NULL
QUALIFY row_number() OVER (
    PARTITION BY s.item_id, s.property_id
    ORDER BY s.updated_utc DESC, s.claim_id ASC
) = 1;

CREATE VIEW published_attributes AS
SELECT item_id, property_id, value_text FROM chosen_claims;

CREATE VIEW attribute_lineage AS
SELECT item_id, property_id, claim_id FROM chosen_claims;
```

### Expected rows

The comparison uses column order and full row multiplicity. JSON `null` represents SQL NULL. An empty string is a value.

```json
{
  "published_attributes": {
    "columns": ["item_id", "property_id", "value_text"],
    "rows": [
      ["Q1", "P1", "blue"],
      ["Q1", "P4", ""],
      ["Q2", "P1", "amber"]
    ]
  },
  "attribute_lineage": {
    "columns": ["item_id", "property_id", "claim_id"],
    "rows": [
      ["Q1", "P1", "C10"],
      ["Q1", "P4", "C6"],
      ["Q2", "P1", "C7"]
    ]
  }
}
```

### Run this check

From the repository root, run the following after reviewing the SQL above. It exercises the inline example in memory using the locked dependencies. It does not launch Airbyte or dbt.

```bash
uv sync --frozen
.venv/bin/python - docs/training_tasks/08-governance-lineage.md <<'PY'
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

**Development.** Offer an explicitly approved property with a recent NULL, a blocked property and a third property with no policy row.

Use four independently generated hidden populations. The cases below describe behaviors to cover. Generate fresh values and keep actual held-out inputs private.

| Population | Construction | Required observation |
| --- | --- | --- |
| primary | Mix allowed, blocked and unlisted properties, with a newer NULL over a valid value. | Only allowed keys with at least one non-NULL value appear. Each has exactly one matching source claim. |
| resampled | Change the policy assignments and shuffle the claims while leaving the schema unchanged. | Both outputs follow the new policy. An empty allowlist yields two empty tables. |
| counterfactual | Place two different values at one timestamp and repeat the winning value in an older claim. | The smallest textual claim ID at the latest eligible time supplies both the value and its sole lineage row. |
| stress | Create many claims per item, repeated values across items and a mix of all-NULL and empty-string groups. | Keys remain unique across both tables. All-NULL groups vanish, and empty strings survive. |

### Mistakes the grader must catch

| Deliberate error | What changes on the example or controlled variant |
| --- | --- |
| Rank every claim before removing NULLs. | C3 wins the first ranking. Removing it drops Q1/P1 from both outputs. |
| Treat missing policy rows as allowed. | Q1/P3 appears with value unknown and claim C5. |
| Break ties by numeric suffix. | C2 supplies green for Q1/P1. Text ordering requires C10 and blue. |
| Join lineage back on item, property and value alone. | Q1/P1 matches both C1 and C10 for blue, creating an extra lineage row. |
| Discard empty strings. | Q1/P4 and its required claim C6 disappear. |

For each required error, execute the incorrect implementation and confirm that the intended check rejects it. Regenerate indistinguishable fixtures. Compilation failures alone do not prove semantic discrimination.

### Reward and release criteria

**Training reward** = `(policy + correctness + lineage) / 3`. Use the [binary stage rules](README.md#binary-stage-rewards). Each stage must pass every applicable hidden check to earn 1.

| Stage | Earns 1 when |
| --- | --- |
| `policy` | Both reports exist with exactly the allowed columns and expose no blocked or unknown property. Recheck both reports under changed policies, including an all-blocked input. |
| `correctness` | `published_attributes` contains every expected key and value exactly once, with no extras. Verify newest non-NULL selection, empty strings and the claim ID tie rule. |
| `lineage` | `attribute_lineage` maps each expected published key one-to-one to the actual winning claim and agrees with the published value. Reject missing, duplicate, extra or incorrect mappings. |

**Example.** The reports obey policy and the published values match, but one trace points to an older claim with the same value. The stages score 1, 1 and 0 for a reward of **⅔**.

Record each stage independently. A disclosure always fails `policy` and blocks release even if other checks pass. Full success requires all three stages. A lineage-only ticket with a supplied feed uses `[lineage]` and scores 0 or 1. Testing live access permissions requires separate roles and audit evidence.

### Acceptance tests to add

Create `tests/test_wd_public_attributes.py` for the generator. For runtime changes, add corresponding integration tests in ELT-Environment. These are planned tests.

- [ ] An explicitly blocked property and an unknown property are both absent. A valid empty string survives.
- [ ] A newer NULL does not suppress an older non-null value. Equal values from distinct claims still require the winning claim ID.
- [ ] Changing the policy without changing the statement rows changes both outputs together. The all-blocked case produces two empty reports.
- [ ] The fixture and independent expected rows above agree. Repeated generation with the same seed preserves IDs and answers.
- [ ] The trusted submission passes every required hidden check. The incomplete loader fails EL. No private files appear in the solver workspace.
- [ ] Assign related sources, sibling tasks and equivalent implementations to a single split. Check overlap against held-out benchmarks before release.

## 5. Expand the family

Start with a small explicit allowlist. Add unknown policies, NULLs and repeated equal values. Finish with a policy-only change and an all-denied population.

| Variant | Change to the public contract | Shortcut to reject |
| --- | --- | --- |
| Effective dates | Add a reporting cutoff and policy validity intervals. Publish the policy version used for each permitted value. | Applying the latest policy retroactively. |
| Source priority | Define a source precedence per property and use it before claim ID to resolve timestamp ties. | Using the smallest claim ID without checking source priority. |
| Dependency lineage | Require all source claims for a derived field and suppress the result if any required source is blocked. | Recording just the last contributor or publishing a partial result. |
