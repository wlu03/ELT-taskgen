# 07 · Performance and storage optimization

[All eight guides](README.md) · **7 of 100 proposed tasks** · Example `osm_link_report`

Preserve two distinct counts while reducing excessive join work. The supplied project is deliberately correct. Task success requires controlled measurement as well as exact answers.

**Completion rule.** First require full semantic correctness. For the proposed timed version, both scale fixtures must beat the published target under a calibrated runner.

This is a build specification. The DuckDB example is executable on synthetic records. The named recipe and task below are proposed additions. Keep this guide on the author side. Its answer and fixture are public examples, so exclude them from the actual evaluation split.

## 1. What the agent receives

Give the agent one installed development workspace, a short launch instruction and one editable `elt/` project. Supply `elt/main.tf` and the dbt files below. The prompt must allow edits to the named SQL. Replace conflicting instructions to initialize a new project. The provider declaration stays intact.

### Launch instruction

> Work in /workspace. Read documentation/README.md, config.yaml, schemas/ and data_model.yaml. Make changes under elt/ only. Preserve the supplied Terraform provider block. Configure Airbyte and sync all listed streams. Use the supplied dbt project and edit its models as requested. Run dbt and verify every required table. Leave one runnable Terraform and dbt project in elt/.

### Ticket in `documentation/README.md`

> The existing report returns correct counts but slows down sharply for heavily linked places. Edit models/place_links.sql to reduce work while preserving the output for every place. Keep the entire input population and the supplied schema.

> Preserve all required rows and column values. The target is at least 20% lower median transformation time than the supplied project on each of two larger datasets. The evaluator includes every staging model and uses a fixed DuckDB version, thread count and memory limit. It excludes the Airbyte load, warms up once and measures seven paired runs. Use the development data to inspect the query plan.

This is a proposed target. Publish the timed ticket only after the benchmark has been calibrated.

### Source contract

| Stream | Staged as | Grain and constraints |
| --- | --- | --- |
| `places` | PostgreSQL | One row per selected Wikidata item. |
| `elements` | Flat file (CSV) | Links from a selected item to OSM objects. Duplicate links can occur. |
| `pages` | Flat file (CSV) | Links from selected items to encyclopedia pages. Duplicate links can occur. |

Expose development rows through the configured backends. Install `config.yaml` with attempt-scoped settings, the standard connector guides, job-status helper and dbt profile. Each `schemas/<stream>.csv` uses the header `column_name,column_description`. All fields are non-null unless marked nullable. Timestamps use UTC.

**`schemas/places.csv`**

```csv
column_name,column_description
qid,Text. Unique Wikidata identifier.
```

**`schemas/elements.csv`**

```csv
column_name,column_description
qid,Text. References places.
element_type,"Text. One of node, way or relation."
element_id,Integer. Unique only within a type for an object.
```

**`schemas/pages.csv`**

```csv
column_name,column_description
qid,Text. References places.
page_key,Text. Stable project-qualified page ID.
```

### Output contract in `data_model.yaml`

```yaml
models:
- name: place_links
  description: One row per item in places, including items without links.
  columns:
  - name: qid
    description: Place identifier.
  - name: element_count
    description: Count distinct pairs of element_type and element_id linked to the item. Zero for none.
  - name: page_count
    description: Count distinct page_key values linked to the item. Zero for none.
```

| Target model | Comparison key | Rows in the example |
| --- | --- | --- |
| `place_links` | `qid` | 4 |

### Submission

Use the DuckDB development path for this example. Complete `elt/main.tf`, apply it, sync the listed Airbyte streams one at a time and wait for success. Read `_airbyte_data` JSON in `landing._airbyte_raw_<stream>`. Use `/duckdb/warehouse.duckdb` with profile `elt_environment` and output schema `elt_models`. Keep `dbt_project.yml`, `models/sources.yml` and model SQL in the same `elt/` project. Run `dbt run --profiles-dir /workspace` from `/workspace/elt`. The harness owns `profiles.yml` and collects the project and connection identifiers.

### Supplied dbt files

**`elt/dbt_project.yml`**

```yaml
name: osm_link_report
version: 1.0.0
config-version: 2
profile: elt_environment
models:
  osm_link_report:
    +materialized: table
```

**`elt/models/sources.yml`**

```yaml
version: 2
sources:
- name: landing
  schema: landing
  tables:
  - name: places
    identifier: _airbyte_raw_places
  - name: elements
    identifier: _airbyte_raw_elements
  - name: pages
    identifier: _airbyte_raw_pages
```

**`elt/models/place_links.sql`**

```sql
with places as (
    select json_extract_string(_airbyte_data, '$.qid') as qid
    from {{ source('landing', 'places') }}
),
elements as (
    select json_extract_string(_airbyte_data, '$.qid') as qid,
           json_extract_string(_airbyte_data, '$.element_type') as element_type,
           cast(json_extract_string(_airbyte_data, '$.element_id') as bigint) as element_id
    from {{ source('landing', 'elements') }}
),
pages as (
    select json_extract_string(_airbyte_data, '$.qid') as qid,
           json_extract_string(_airbyte_data, '$.page_key') as page_key
    from {{ source('landing', 'pages') }}
)
select p.qid,
       count(distinct (e.element_type, e.element_id))
           filter (where e.element_id is not null) as element_count,
       count(distinct w.page_key) as page_count
from places p
left join elements e on e.qid = p.qid
left join pages w on w.qid = p.qid
group by p.qid
```

## 2. Author the task

Source candidate · [wikimedia/linked-openstreetmap-wikidata-wikipedia-wikivoyage](https://huggingface.co/datasets/wikimedia/linked-openstreetmap-wikidata-wikipedia-wikivoyage)

Project complete sets of linked elements and pages for selected Wikidata items. Construct high-cardinality groups for the skew test. Preserve OSM element type alongside its ID. Record the repository revision, exact object paths, extraction code, key selection and digest of each output. Treat these columns as a proposed projection. Verify the source schema and allowed use before expansion. The base checkout has five intake pools. Add a reviewed adapter for these rows or begin with a synthetic test fixture.

**Source preparation.** Use the [loader guide](adding-a-data-loader.md) and [inventory](data-sources.md) for `OSM`. Example files at [52211cd9](https://huggingface.co/datasets/wikimedia/linked-openstreetmap-wikidata-wikipedia-wikivoyage/tree/52211cd980c87e42273913627f92d080f54d492f) include [links.parquet](https://huggingface.co/datasets/wikimedia/linked-openstreetmap-wikidata-wikipedia-wikivoyage/blob/52211cd980c87e42273913627f92d080f54d492f/links.parquet), [openstreetmap.parquet](https://huggingface.co/datasets/wikimedia/linked-openstreetmap-wikidata-wikipedia-wikivoyage/blob/52211cd980c87e42273913627f92d080f54d492f/openstreetmap.parquet), [wikipedia.parquet](https://huggingface.co/datasets/wikimedia/linked-openstreetmap-wikidata-wikipedia-wikivoyage/blob/52211cd980c87e42273913627f92d080f54d492f/wikipedia.parquet).

[Recipe design](10-task-recipe-generation.md) · [Difficulty criteria](11-difficulty-scoring.md) · [Mutation tests](12-mutation-generation.md) · [Stage verification](16-verifier-architecture.md)

### Private design record

The following YAML is proposed authoring metadata for an implementation issue. The existing CLI does not accept it as a five-source intake manifest.

```yaml
recipe_id: linked_place_counts_v1
task_id: osm_link_report
objective: optimize
starter: slow
evaluation: timed_regression
scoring:
  stages: [correctness, performance]
  requires:
    performance: [correctness]
required_marts:
- place_links
source: wikimedia/linked-openstreetmap-wikidata-wikipedia-wikivoyage
```

### Implementation sequence

1. **Construct matched inputs.** Project distinct place IDs and independent object and page links. Preserve node, way and relation types. Make the page key unique across language and project. Keep some duplicate links, isolated places and places with just one link type.
2. **Build and pin the baseline.** Seed the existing model below. Check that it returns correct results on all fixtures and that heavily linked items create a large intermediate join. Freeze the project digest and a common input snapshot for each candidate-baseline comparison.
3. **Implement correctness first.** Use `generation/graph_plan.py` as a reference for composite-key counting. Independently accumulate distinct object pairs and page keys per item. Compare the entire set of places. No partial filtering or reading prior outputs is permitted.
4. **Measure the complete transformation.** For each scale fixture pin the engine, dbt adapter, threads, memory, CPU allocation and input snapshot. Restore isolated copies before each run. Use one warm-up and seven randomized baseline-candidate pairs. Time the entire dbt transformation including staging work. Exclude loading and harness setup.
5. **Qualify the threshold.** For each fixture compute median(candidate elapsed) / median(baseline elapsed). The proposed pass rule requires both ratios at most 0.80. Verify that a trusted solution passes and an unchanged baseline fails. Before admission repeat the baseline against itself to establish noise bounds. Discard unstable trials, broken clocks and host contention as infrastructure errors.

### Repository changes

Work from `src/elt_taskgen/` in this repository. Existing files are linked at the reviewed revision.

- Define typed tables, keys, relationships, backend assignments and output models in a validated [`TaskIR`](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/models.py). Record the source identity and allowlist separately. Use `osm_link_report` only as the example ID. Give distinct accepted instances reproducible IDs.
- Add `linked_place_counts_v1` to the [opt-in training registry](10-task-recipe-generation.md) and define a typed eligibility check following [recipe assignment](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_assignment.py). Reject incomplete schemas before SQL generation.
- Implement the operation plan, mutation builder and distinguishing examples alongside [the recipe families](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_admission.py). Validate the exact target set. Keep supporting reports out of the declared stage list.
- Rebuild the [reference solution](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/solution.py), regenerate the public specification and [freeze expected results](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/gold.py) after finalizing the plans. Export through [the combined exporter](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/export/eltbench.py) and verify the installed public files.
- Add explicit starter support to the exporter and [workspace installer](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/training/workspace.py). Preserve the provider-only initial Terraform file. Hash the approved dbt starter, bind it to the release, copy it into the editable tree on initial installation and replay only the submitted project on hidden attempts. Update [the prompt](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/agents/SWE-agent/config/elt_fc.yaml) and test [artifact collection](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/runner.py) in ELT-Environment.

### Additional execution requirements

For a storage variant, expose the physical requirement in the ticket, such as touched partitions or scanned bytes. Use engine telemetry and controlled repeated reads. The ordinary table comparison cannot verify pruning, file layout or index selection. Keep this objective out of the training queue until the measurements are reproducible.

## 3. Verify the business logic locally

This self-contained example uses typed DuckDB tables. The SQL runs on the author side after extraction. The submitted dbt project must parse the actual raw fields. Keep generated gold, oracle SQL, answer keys and evaluation fixtures out of the agent workspace.

### Typed fixture and reference

```sql
CREATE TABLE places (qid VARCHAR PRIMARY KEY);
CREATE TABLE elements (
    qid VARCHAR NOT NULL REFERENCES places(qid),
    element_type VARCHAR NOT NULL,
    element_id BIGINT NOT NULL
);
CREATE TABLE pages (
    qid VARCHAR NOT NULL REFERENCES places(qid),
    page_key VARCHAR NOT NULL
);
INSERT INTO places VALUES ('Q1'), ('Q2'), ('Q3'), ('Q4');
INSERT INTO elements VALUES
    ('Q1', 'node', 7), ('Q1', 'node', 7), ('Q1', 'way', 7),
    ('Q2', 'relation', 8);
INSERT INTO pages VALUES
    ('Q1', 'en:11'), ('Q1', 'en:11'), ('Q1', 'fr:11'),
    ('Q4', 'en:12');

CREATE VIEW place_links AS
WITH object_counts AS (
    SELECT qid, count(DISTINCT (element_type, element_id)) AS n
    FROM elements GROUP BY qid
), page_counts AS (
    SELECT qid, count(DISTINCT page_key) AS n
    FROM pages GROUP BY qid
)
SELECT p.qid, coalesce(e.n, 0) AS element_count,
       coalesce(w.n, 0) AS page_count
FROM places AS p
LEFT JOIN object_counts AS e USING (qid)
LEFT JOIN page_counts AS w USING (qid);
```

### Expected rows

The comparison uses column order and full row multiplicity. JSON `null` represents SQL NULL. An empty string is a value.

```json
{
  "place_links": {
    "columns": ["qid", "element_count", "page_count"],
    "rows": [
      ["Q1", 2, 2],
      ["Q2", 1, 0],
      ["Q3", 0, 0],
      ["Q4", 0, 1]
    ]
  }
}
```

### Run this check

From the repository root, run the following after reviewing the SQL above. It exercises the inline example in memory using the locked dependencies. It does not launch Airbyte or dbt.

```bash
uv sync --frozen
.venv/bin/python - docs/training_tasks/07-performance-storage.md <<'PY'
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

**Development.** Use one place with multiple pages and objects, another with only objects and a third with no links. Include a node and a way with the same numeric ID.

Use four independently generated hidden populations. The cases below describe behaviors to cover. Generate fresh values and keep actual held-out inputs private.

| Population | Construction | Required observation |
| --- | --- | --- |
| primary | Sample complete groups of places with zero, one and both kinds of links. | Every place occurs once. Compare typed object sets and full page keys independently. |
| resampled | Rename place IDs, shuffle input rows and repeat existing links on both sides. | Counts per renamed place remain unchanged. |
| counterfactual | Reuse a numeric ID across node, way and relation, and a page number across two language projects. | The test place has three objects and two pages regardless of duplicate links. |
| stress | Use two larger fixtures with matched input sizes. Spread links evenly in one and concentrate links on a few places in the other. | Require correct results first. In the timed version each median must be at most 80% of its paired baseline. |

### Mistakes the grader must catch

| Deliberate error | What changes on the example or controlled variant |
| --- | --- |
| Count distinct numeric element IDs alone. | Q1 has one object instead of two because node 7 and way 7 collapse. |
| Count rows after joining both raw link sets. | The three object rows and three page rows for Q1 produce nine joined rows. Both raw counts become nine. |
| Use inner joins for both aggregates. | Only Q1 remains. Q2, Q3 and Q4 disappear. |
| Omit the zero defaults. | Q3 has two NULL counts. Q2 and Q4 each have one. |

For each required error, execute the incorrect implementation and confirm that the intended check rejects it. Regenerate indistinguishable fixtures. Compilation failures alone do not prove semantic discrimination.

### Reward and release criteria

**Training reward** = `(correctness + performance) / 2`. Use the [binary stage rules](README.md#binary-stage-rewards). Each stage must pass every applicable hidden check to earn 1.

| Stage | Earns 1 when |
| --- | --- |
| `correctness` | `place_links` has the required schema, all expected place IDs and both correct distinct counts on every hidden input, including both timed workloads. |
| `performance` | Correctness passes and median candidate time divided by median baseline time is at most 0.80 on **each** of the balanced and skewed workloads. |

**Example.** A correct query with time ratios 0.74 and 0.81 earns **½**. Ratios 0.74 and 0.80 earn **1**. A faster query missing one place earns **0**.

An unchanged, correct baseline earns ½ when it misses the speed target. Keep both ratios as diagnostics. Use one warm-up and seven randomized paired runs under identical engine, CPU, memory and thread settings. Include staging models and exclude Airbyte. If the timing harness is unstable, invalidate the attempt and rerun it. Reserve `optimization_pass` for both stages passing.

### Acceptance tests to add

Create `tests/test_osm_link_report.py` for the generator. For runtime changes, add corresponding integration tests in ELT-Environment. These are planned tests.

- [ ] The same numeric ID for a node and a way denotes two distinct objects. Duplicate links count once.
- [ ] The original slow model passes all result checks and fails the calibrated speed criterion. A fast answer missing one place fails.
- [ ] A known optimized implementation passes both balanced and skewed inputs. Every extra staging model contributes to measured elapsed time.
- [ ] The fixture and independent expected rows above agree. Repeated generation with the same seed preserves IDs and answers.
- [ ] The trusted submission passes every required hidden check. The incomplete loader fails EL. No private files appear in the solver workspace.
- [ ] Assign related sources, sibling tasks and equivalent implementations to a single split. Check overlap against held-out benchmarks before release.

## 5. Expand the family

Start with independently counted results on small data. Scale balanced and skewed inputs separately. Graduate to timing only where the trusted rewrite gives a stable and measurable advantage.

| Variant | Change to the public contract | Shortcut to reject |
| --- | --- | --- |
| Language coverage | Return the distinct number of language projects per place. Define how project-qualified page keys are parsed. | Counting all page links as separate languages. |
| Regional aggregation | Add a place-to-region mapping and count unique linked objects within each region. | Summing per-place counts when a single object links to two places in a region. |
| Partitioned export | Publish a partitioned table and specify partition keys and a file-count budget. Inspect the actual storage layout. | Returning correct records while creating excessive tiny files. |
