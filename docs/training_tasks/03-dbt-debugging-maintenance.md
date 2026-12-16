# 03 · dbt debugging, maintenance and refactoring

[All eight guides](README.md) · **15 of 100 proposed tasks** · Example `oa_top_works`

Train a repair against a compiling project. The main symptom is unstable membership around rank 20. The second model protects the full-year totals from regression.

**Completion rule.** Record a repair pass only when the unmodified starter fails the intended case and the candidate passes both reports on the complete hidden suite.

This is a build specification. The DuckDB example is executable on synthetic records. The named recipe and task below are proposed additions. Keep this guide on the author side. Its answer and fixture are public examples, so exclude them from the actual evaluation split.

## 1. What the agent receives

Give the agent one installed development workspace, a short launch instruction and one editable `elt/` project. Supply `elt/main.tf` and the dbt files below. The prompt must allow edits to the named SQL. Replace conflicting instructions to initialize a new project. The provider declaration stays intact.

### Launch instruction

> Work in /workspace. Read documentation/README.md, config.yaml, schemas/ and data_model.yaml. Make changes under elt/ only. Preserve the supplied Terraform provider block. Configure Airbyte and sync all listed streams. Use the supplied dbt project and edit its models as requested. Run dbt and verify every required table. Leave one runnable Terraform and dbt project in elt/.

### Ticket in `documentation/README.md`

> After reloading the same snapshot, the published top 20 changes. Reproduce the issue and repair models/top_works.sql. Keep the existing annual_totals output and the public columns of both models. Use the supplied project. You may add staging models.

### Source contract

| Stream | Staged as | Grain and constraints |
| --- | --- | --- |
| `works` | PostgreSQL | One row per work. All fields are present. |

Expose development rows through the configured backends. Install `config.yaml` with attempt-scoped settings, the standard connector guides, job-status helper and dbt profile. Each `schemas/<stream>.csv` uses the header `column_name,column_description`. All fields are non-null unless marked nullable. Timestamps use UTC.

**`schemas/works.csv`**

```csv
column_name,column_description
work_id,"Text. Unique work ID, compared as case-sensitive text."
publication_year,Integer. Calendar year of publication.
cited_by_count,Integer. Citation count at the snapshot.
```

### Output contract in `data_model.yaml`

```yaml
models:
- name: top_works
  description: Up to 20 works per publication year. One row per year and position.
  columns:
  - name: publication_year
    description: Year of publication.
  - name: work_id
    description: Selected work ID.
  - name: cited_by_count
    description: Source citation count.
  - name: position
    description: Number consecutively from 1 within each year by citation count descending and then work ID ascending
      as text. Keep all works in short years.
- name: annual_totals
  description: One row per publication year across all works.
  columns:
  - name: publication_year
    description: Year of publication.
  - name: work_count
    description: Count of works before any top-20 filter.
  - name: total_citations
    description: Sum of citation counts across all works in the year.
```

| Target model | Comparison key | Rows in the example |
| --- | --- | --- |
| `top_works` | `publication_year`, `position` | 23 |
| `annual_totals` | `publication_year` | 2 |

### Submission

Use the DuckDB development path for this example. Complete `elt/main.tf`, apply it, sync the listed Airbyte streams one at a time and wait for success. Read `_airbyte_data` JSON in `landing._airbyte_raw_<stream>`. Use `/duckdb/warehouse.duckdb` with profile `elt_environment` and output schema `elt_models`. Keep `dbt_project.yml`, `models/sources.yml` and model SQL in the same `elt/` project. Run `dbt run --profiles-dir /workspace` from `/workspace/elt`. The harness owns `profiles.yml` and collects the project and connection identifiers.

### Supplied dbt files

**`elt/dbt_project.yml`**

```yaml
name: oa_top_works
version: 1.0.0
config-version: 2
profile: elt_environment
models:
  oa_top_works:
    +materialized: table
```

**`elt/models/sources.yml`**

```yaml
version: 2
sources:
- name: landing
  schema: landing
  tables:
  - name: works
    identifier: _airbyte_raw_works
```

**`elt/models/annual_totals.sql`**

```sql
select
    cast(json_extract_string(_airbyte_data, '$.publication_year') as integer) as publication_year,
    count(*) as work_count,
    sum(cast(json_extract_string(_airbyte_data, '$.cited_by_count') as bigint)) as total_citations
from {{ source('landing', 'works') }}
group by 1
```

**`elt/models/top_works.sql`**

```sql
with works as (
    select
        json_extract_string(_airbyte_data, '$.work_id') as work_id,
        cast(json_extract_string(_airbyte_data, '$.publication_year') as integer) as publication_year,
        cast(json_extract_string(_airbyte_data, '$.cited_by_count') as bigint) as cited_by_count
    from {{ source('landing', 'works') }}
),
ranked as (
    select publication_year, work_id, cited_by_count,
           row_number() over (
               partition by publication_year
               order by cited_by_count desc
           ) as position
    from works
)
select publication_year, work_id, cited_by_count, position
from ranked
where position <= 20
```

## 2. Author the task

Source candidate · [Mearman/OpenAlex](https://huggingface.co/datasets/Mearman/OpenAlex)

Project works with integer year, nonnegative citations and a stable unique work ID. Reuse the DE-062 tie cases. Select years with both long and short lists. Record the repository revision, exact object paths, extraction code, key selection and digest of each output. Treat these columns as a proposed projection. Verify the source schema and allowed use before expansion. The base checkout has five intake pools. Add a reviewed adapter for these rows or begin with a synthetic test fixture.

**Source preparation.** Use the [loader guide](adding-a-data-loader.md) and [inventory](data-sources.md) for `OA`. Example files at [bdf0ed57](https://huggingface.co/datasets/Mearman/OpenAlex/tree/bdf0ed5753f3f17ec65c83bda8e55b6d2c845bea) include [part_0000.jsonl.gz](https://huggingface.co/datasets/Mearman/OpenAlex/blob/bdf0ed5753f3f17ec65c83bda8e55b6d2c845bea/data/works/updated_date%3D2025-07-30/part_0000.jsonl.gz). The [runnable example](../../examples/huggingface/load_openalex.py) prepares the development records for this exercise.

[Recipe design](10-task-recipe-generation.md) · [Difficulty criteria](11-difficulty-scoring.md) · [Mutation tests](12-mutation-generation.md) · [Stage verification](16-verifier-architecture.md)

### Private design record

The following YAML is proposed authoring metadata for an implementation issue. The existing CLI does not accept it as a five-source intake manifest.

```yaml
recipe_id: annual_top_works_v1
task_id: oa_top_works
objective: repair
starter: broken
evaluation: seeded_regression
scoring:
  stages: [bug_fix, regression]
required_marts:
- top_works
- annual_totals
source: Mearman/OpenAlex
```

### Implementation sequence

1. **Build the fixture.** Project work IDs as text. Reject missing IDs, invalid years and negative counts. Select one year with more than 20 works and a tie spanning the cutoff. Add a short year. Keep all tied candidates in the same slice.
2. **Generate gold before the defect.** Build a trusted annual ranking and a second model computed from the unfiltered works. Use `generation/recipe_plan.py` as the ranking pattern. Compute a separate reference with a stable text sort on the full identifier. Verify positions are unique and gap-free per year.
3. **Seed one scoped failure.** Drop the secondary ordering from the candidate only. Leave annual totals correct. Materialize the SQL on the installed raw JSON streams. Do not copy the full private reference or diagnostic comments into the starter. Store a digest of every starter file outside the solver workspace.
4. **Verify reproducibility.** Run the starter on forward, reversed and seeded shuffled order. Demand at least one wrong membership or rank. Reject this task seed if the defect is invisible. Confirm the known repair passes all permutations and unaffected totals.
5. **Handle alternate valid fixes.** The requested behavior allows equivalent SQL implementations and extra staging models. Compare every row and declared output column. For a separate refactor task, state the required dependency change publicly and add a trusted dbt manifest check.

### Repository changes

Work from `src/elt_taskgen/` in this repository. Existing files are linked at the reviewed revision.

- Define typed tables, keys, relationships, backend assignments and output models in a validated [`TaskIR`](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/models.py). Record the source identity and allowlist separately. Use `oa_top_works` only as the example ID. Give distinct accepted instances reproducible IDs.
- Add `annual_top_works_v1` to the [opt-in training registry](10-task-recipe-generation.md) and define a typed eligibility check following [recipe assignment](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_assignment.py). Reject incomplete schemas before SQL generation.
- Implement the operation plan, mutation builder and distinguishing examples alongside [the recipe families](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_admission.py). This example needs multiple outputs. The standard family helper appends a single mart. Build or extend the complete ordered mart list together, validate dependencies and test that each defect changes a graded output. Avoid extra unrelated default marts.
- Rebuild the [reference solution](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/solution.py), regenerate the public specification and [freeze expected results](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/gold.py) after finalizing the plans. Export through [the combined exporter](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/export/eltbench.py) and verify the installed public files.
- Add explicit starter support to the exporter and [workspace installer](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/training/workspace.py). Preserve the provider-only initial Terraform file. Hash the approved dbt starter, bind it to the release, copy it into the editable tree on initial installation and replay only the submitted project on hidden attempts. Update [the prompt](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/agents/SWE-agent/config/elt_fc.yaml) and test [artifact collection](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/runner.py) in ELT-Environment.

### Additional execution requirements

Extend the same starter mechanism to joined row multiplication and missing entities. For a pure refactor, begin from a correct baseline, publish a structural constraint such as moving shared logic into one staging model, and compare both the dbt dependency manifest and all outputs.

## 3. Verify the business logic locally

This self-contained example uses typed DuckDB tables. The SQL runs on the author side after extraction. The submitted dbt project must parse the actual raw fields. Keep generated gold, oracle SQL, answer keys and evaluation fixtures out of the agent workspace.

### Typed fixture and reference

```sql
CREATE TABLE works (
    work_id VARCHAR PRIMARY KEY,
    publication_year INTEGER NOT NULL,
    cited_by_count INTEGER NOT NULL
);
INSERT INTO works
SELECT 'W' || (100 + i)::VARCHAR, 2003, 19 - i
FROM range(1, 18) AS r(i);
INSERT INTO works VALUES
    ('W9', 2003, 1), ('W3', 2003, 1), ('W2', 2003, 1),
    ('W12', 2003, 1), ('W11', 2003, 1), ('W10', 2003, 1),
    ('W22', 2016, 9), ('W21', 2016, 9), ('W23', 2016, 0);

CREATE VIEW top_works AS
SELECT publication_year, work_id, cited_by_count,
       ROW_NUMBER() OVER (
           PARTITION BY publication_year
           ORDER BY cited_by_count DESC, work_id ASC
       ) AS position
FROM works
QUALIFY position <= 20;

CREATE VIEW annual_totals AS
SELECT publication_year, COUNT(*) AS work_count,
       SUM(cited_by_count) AS total_citations
FROM works
GROUP BY publication_year;
```

### Expected rows

The comparison uses column order and full row multiplicity. JSON `null` represents SQL NULL. An empty string is a value.

```json
{
  "top_works": {
    "columns": ["publication_year", "work_id", "cited_by_count", "position"],
    "rows": [
      [2003, "W101", 18, 1],
      [2003, "W102", 17, 2],
      [2003, "W103", 16, 3],
      [2003, "W104", 15, 4],
      [2003, "W105", 14, 5],
      [2003, "W106", 13, 6],
      [2003, "W107", 12, 7],
      [2003, "W108", 11, 8],
      [2003, "W109", 10, 9],
      [2003, "W110", 9, 10],
      [2003, "W111", 8, 11],
      [2003, "W112", 7, 12],
      [2003, "W113", 6, 13],
      [2003, "W114", 5, 14],
      [2003, "W115", 4, 15],
      [2003, "W116", 3, 16],
      [2003, "W117", 2, 17],
      [2003, "W10", 1, 18],
      [2003, "W11", 1, 19],
      [2003, "W12", 1, 20],
      [2016, "W21", 9, 1],
      [2016, "W22", 9, 2],
      [2016, "W23", 0, 3]
    ]
  },
  "annual_totals": {
    "columns": ["publication_year", "work_count", "total_citations"],
    "rows": [
      [2003, 23, 176],
      [2016, 3, 18]
    ]
  }
}
```

### Run this check

From the repository root, run the following after reviewing the SQL above. It exercises the inline example in memory using the locked dependencies. It does not launch Airbyte or dbt.

```bash
uv sync --frozen
.venv/bin/python - docs/training_tasks/03-dbt-debugging-maintenance.md <<'PY'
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

**Development.** Offer 23 works in one year with the last six tied and three works in another year. Seed an existing dbt model that compiles and returns rows.

Use four independently generated hidden populations. The cases below describe behaviors to cover. Generate fresh values and keep actual held-out inputs private.

| Population | Construction | Required observation |
| --- | --- | --- |
| primary | Generate one year with 25 works, ties at ranks 19–22 and another year with 7 works. | Return 20 and 7 positions respectively, with totals over all 25 and 7. |
| resampled | Use fresh IDs and years. Generate 22 works for one year, then remove its three leaders before computing the reference. | Return all 19 survivors and recompute their positions and totals. No former winner remains. |
| counterfactual | Tie 21 works on the same citation count, including W10 and W2. Repeat with the source order reversed. | Membership and positions are identical in both orders. W10 precedes W2. |
| stress | Combine one year with 1,000 tied works and 100 years with one work each. Shuffle the inputs. | Return 120 ranking rows and 101 annual totals. The large year contributes its 20 lexically smallest IDs. |

### Mistakes the grader must catch

| Deliberate error | What changes on the example or controlled variant |
| --- | --- |
| Order only by descending citations. | W9, W3 and W2 can displace W10, W11 and W12 at positions 18–20 in 2003. Reverse tied input order to expose instability. |
| Sort by the numeric suffix of work_id. | The 2003 cutoff admits W2, W3 and W9 instead of W10, W11 and W12. |
| Use RANK on citation counts alone. | All six tied 2003 works share rank 18, so 23 rows qualify. |
| Compute annual totals from the top 20. | The 2003 count drops from 23 to 20 and its citation sum drops from 176 to 173. |

For each required error, execute the incorrect implementation and confirm that the intended check rejects it. Regenerate indistinguishable fixtures. Compilation failures alone do not prove semantic discrimination.

### Reward and release criteria

**Training reward** = `(bug_fix + regression) / 2`. Use the [binary stage rules](README.md#binary-stage-rewards). Each stage must pass every applicable hidden check to earn 1.

| Stage | Earns 1 when |
| --- | --- |
| `bug_fix` | Every failing ranking case now passes. Check selected IDs, positions, citation counts, short years and the cutoff after changing input order. |
| `regression` | All previously passing checks remain green, including `annual_totals` over all works and the public columns of both models. |

**Example.** An unchanged annual report with a broken ranking earns **½**. Fixing the ranking while breaking the annual report also earns **½**. Only two passing stages solve the repair.

Before releasing the task, verify that the starter fails a target test and passes every regression test. This is an admission check. It contributes no reward. For a refactor, replace `bug_fix` with the requested structural change and verify it against the dbt manifest.

### Acceptance tests to add

Create `tests/test_oa_top_works.py` for the generator. For runtime changes, add corresponding integration tests in ELT-Environment. These are planned tests.

- [ ] A year of 23 tied candidates returns 20 consecutive positions. W10 precedes W2 under text ordering.
- [ ] Removing prior winners changes the selected IDs. A short year returns all available works.
- [ ] Annual totals reflect every work in the year. A correct annual report alone never marks the repair solved.
- [ ] The fixture and independent expected rows above agree. Repeated generation with the same seed preserves IDs and answers.
- [ ] The trusted submission passes every required hidden check. The incomplete loader fails EL. No private files appear in the solver workspace.
- [ ] Assign related sources, sibling tasks and equivalent implementations to a single split. Check overlap against held-out benchmarks before release.

## 5. Expand the family

Start with a compiling starter and one defect. Move to a second dependent report only after each isolated failure has a reproducible test. Use two defects together only when both contribute unique failing cases.

| Variant | Change to the public contract | Shortcut to reject |
| --- | --- | --- |
| Venue rankings | Add a venue key and restart positions within each venue and year. | Partitioning only by year. |
| Citation bands | Publish all works in the top three distinct citation counts per year, including ties. | Limiting each year to three works. |
| Annual citation share | Add each ranked work’s share of all citations in its year. Return zero for a zero denominator. | Using a top-20 denominator. |
