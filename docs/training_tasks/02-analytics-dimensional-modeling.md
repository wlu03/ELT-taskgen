# 02 · SQL, analytics and dimensional modeling

[All eight guides](README.md) · **20 of 100 proposed tasks** · Example `mb_label_activity`

Test a many-to-many bridge, a complete dimension and a deterministic winner in one model. A repeated catalog credit must not change the result.

**Completion rule.** Require one row for every directory key, with exact counts and a deterministic winning release. Two labels can legitimately receive credit for the same track.

This is a build specification. The DuckDB example is executable on synthetic records. The named recipe and task below are proposed additions. Keep this guide on the author side. Its answer and fixture are public examples, so exclude them from the actual evaluation split.

## 1. What the agent receives

Give the agent one installed development workspace, a short launch instruction and one editable `elt/` project. The agent receives the provider declaration in `elt/main.tf`. It creates the dbt project, source declarations and models.

### Launch instruction

> Work in /workspace. Read documentation/README.md, config.yaml, schemas/ and data_model.yaml. Make changes under elt/ only. Preserve the supplied Terraform provider block. Configure Airbyte and sync all listed streams. Create a dbt project in elt/ using profile elt_environment. Run dbt and verify every required table. Leave one runnable Terraform and dbt project in elt/.

### Ticket in `documentation/README.md`

> Build an activity report for the label directory. A release can credit several labels and can repeat one label under different catalog numbers. Show every label, including those without a credited release.

### Source contract

| Stream | Staged as | Grain and constraints |
| --- | --- | --- |
| `labels` | PostgreSQL | One directory row per label. |
| `release_labels` | PostgreSQL | Release credits. The same label and release may appear multiple times. |
| `tracks` | Flat file (CSV) | One track occurrence per track ID. A release can have no tracks. |

Expose development rows through the configured backends. Install `config.yaml` with attempt-scoped settings, the standard connector guides, job-status helper and dbt profile. Each `schemas/<stream>.csv` uses the header `column_name,column_description`. All fields are non-null unless marked nullable. Timestamps use UTC.

**`schemas/labels.csv`**

```csv
column_name,column_description
label_id,Text. Unique label key.
label_name,"Text. Display name, which can repeat."
```

**`schemas/release_labels.csv`**

```csv
column_name,column_description
label_id,Text. References labels.
release_id,Text. Release identifier.
catalog_no,"Text, nullable. Catalog number."
```

**`schemas/tracks.csv`**

```csv
column_name,column_description
track_id,Text. Unique track occurrence.
release_id,Text. Release identifier.
```

### Output contract in `data_model.yaml`

```yaml
models:
- name: label_activity
  description: One row per label ID, including labels with no credits.
  columns:
  - name: label_id
    description: Label identifier.
  - name: release_count
    description: Distinct credited releases. Use zero for none.
  - name: track_count
    description: Track occurrences on those releases, counted once per label and track. Use zero for none.
  - name: largest_release_id
    description: Credited release with most tracks, including releases with zero tracks. Resolve ties by ascending
      release ID as case-sensitive text. NULL if no credit.
```

| Target model | Comparison key | Rows in the example |
| --- | --- | --- |
| `label_activity` | `label_id` | 4 |

### Submission

Use the DuckDB development path for this example. Complete `elt/main.tf`, apply it, sync the listed Airbyte streams one at a time and wait for success. Read `_airbyte_data` JSON in `landing._airbyte_raw_<stream>`. Use `/duckdb/warehouse.duckdb` with profile `elt_environment` and output schema `elt_models`. Keep `dbt_project.yml`, `models/sources.yml` and model SQL in the same `elt/` project. Run `dbt run --profiles-dir /workspace` from `/workspace/elt`. The harness owns `profiles.yml` and collects the project and connection identifiers.

## 2. Author the task

Source candidate · [PGSCOM/musicbrainz-dump-2026-10-17](https://huggingface.co/datasets/PGSCOM/musicbrainz-dump-2026-10-17)

Project core label, release-label and medium/track relationships. Retain uncredited labels, repeated credits and multi-label releases. Track IDs below are unique track occurrences. Record the repository revision, exact object paths, extraction code, key selection and digest of each output. Treat these columns as a proposed projection. Verify the source schema and allowed use before expansion. The base checkout has five intake pools. Add a reviewed adapter for these rows or begin with a synthetic test fixture.

**Source preparation.** Use the [loader guide](adding-a-data-loader.md) and [inventory](data-sources.md) for `MB`. Example files at [c784cc20](https://huggingface.co/datasets/PGSCOM/musicbrainz-dump-2026-10-17/tree/c784cc20de56df504f2f971343cbe8d0057c6819) include [mbdump.tar.bz2](https://huggingface.co/datasets/PGSCOM/musicbrainz-dump-2026-10-17/blob/c784cc20de56df504f2f971343cbe8d0057c6819/mbdump.tar.bz2), [SHA256SUMS](https://huggingface.co/datasets/PGSCOM/musicbrainz-dump-2026-10-17/blob/c784cc20de56df504f2f971343cbe8d0057c6819/SHA256SUMS).

[Recipe design](10-task-recipe-generation.md) · [Difficulty criteria](11-difficulty-scoring.md) · [Mutation tests](12-mutation-generation.md) · [Stage verification](16-verifier-architecture.md)

### Private design record

The following YAML is proposed authoring metadata for an implementation issue. The existing CLI does not accept it as a five-source intake manifest.

```yaml
recipe_id: label_activity_v1
task_id: mb_label_activity
objective: build
starter: provider
evaluation: combined
scoring:
  stages: [results, modeling]
required_marts:
- label_activity
source: PGSCOM/musicbrainz-dump-2026-10-17
```

### Implementation sequence

1. **Project the dump.** Restore the relevant MusicBrainz core tables with the matching schema. Resolve track to medium to release. Preserve the original track occurrence key even if several tracks refer to one recording. Use the label directory, including zero-credit labels.
2. **Construct complete groups.** Select label IDs first. Pull every release-label credit and all track occurrences for each selected release. Do not slice the credit and track tables independently. Use release identifiers as canonical text and fix their lexicographic ordering in the public model.
3. **Bind the model.** Use `generation/graph_plan.py` and `multi_bridge_dedup_v1` as patterns for bridge identity. First establish the set of label and release pairs. Keep zero-track releases in the ranking, then join the summary back to the full label dimension. Do not infer uniqueness from display names.
4. **Create an independent oracle.** Use a set of releases per label and a set of track IDs per release. For each directory row compute the size of the release set, the sum of the corresponding set sizes, and the first release ordered by descending size then ascending text ID. Emit NULL for the winner only when no release is credited.
5. **Prove invariance.** Repeat an existing credit under a different catalog number. The entire output must be unchanged. Then add a distinct track to one shared release. Every credited label must gain exactly one track.

### Repository changes

Work from `src/elt_taskgen/` in this repository. Existing files are linked at the reviewed revision.

- Define typed tables, keys, relationships, backend assignments and output models in a validated [`TaskIR`](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/models.py). Record the source identity and allowlist separately. Use `mb_label_activity` only as the example ID. Give distinct accepted instances reproducible IDs.
- Add `label_activity_v1` to the [opt-in training registry](10-task-recipe-generation.md) and define a typed eligibility check following [recipe assignment](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_assignment.py). Reject incomplete schemas before SQL generation.
- Implement the operation plan, mutation builder and distinguishing examples alongside [the recipe families](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/generation/recipe_admission.py). Validate the exact target set. Keep supporting reports out of the declared stage list.
- Rebuild the [reference solution](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/solution.py), regenerate the public specification and [freeze expected results](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/reference/gold.py) after finalizing the plans. Export through [the combined exporter](https://github.com/wlu03/ELT-taskgen/blob/ece00e6473ea33ddde9b7a64e27e7f4ee27999fc/src/elt_taskgen/export/eltbench.py) and verify the installed public files.

### Additional execution requirements

Add a release dimension and a second mart for release-level adoption. If the next objective is fractional attribution, explicitly change the metric definition and denominator. Keep variants derived from the same underlying credits in one split.

## 3. Verify the business logic locally

This self-contained example uses typed DuckDB tables. The SQL runs on the author side after extraction. The submitted dbt project must parse the actual raw fields. Keep generated gold, oracle SQL, answer keys and evaluation fixtures out of the agent workspace.

### Typed fixture and reference

```sql
CREATE TABLE labels (
  label_id VARCHAR PRIMARY KEY, label_name VARCHAR NOT NULL
);
INSERT INTO labels VALUES
  ('L1', 'Amber'), ('L2', 'Amber'), ('L3', 'Violet'), ('L4', 'Indigo');

CREATE TABLE release_labels (
  label_id VARCHAR NOT NULL, release_id VARCHAR NOT NULL, catalog_no VARCHAR
);
INSERT INTO release_labels VALUES
  ('L1', 'R1', 'A-01'), ('L1', 'R1', 'A-02'),
  ('L1', 'R2', 'A-03'), ('L3', 'R2', 'V-01'), ('L4', 'R0', NULL);

CREATE TABLE tracks (
  track_id VARCHAR PRIMARY KEY, release_id VARCHAR NOT NULL
);
INSERT INTO tracks VALUES
  ('T1', 'R1'), ('T2', 'R1'), ('T3', 'R1'),
  ('T4', 'R2'), ('T5', 'R2'), ('T6', 'R2');

CREATE VIEW label_activity AS
WITH credits AS (
  SELECT DISTINCT label_id, release_id FROM release_labels
), sizes AS (
  SELECT release_id, count(*) AS n_tracks
  FROM tracks GROUP BY release_id
)
SELECT l.label_id,
       count(c.release_id) AS release_count,
       coalesce(sum(s.n_tracks), 0) AS track_count,
       first(c.release_id ORDER BY coalesce(s.n_tracks, 0) DESC,
                                   c.release_id ASC) AS largest_release_id
FROM labels AS l
LEFT JOIN credits AS c ON c.label_id = l.label_id
LEFT JOIN sizes AS s ON s.release_id = c.release_id
GROUP BY l.label_id;
```

### Expected rows

The comparison uses column order and full row multiplicity. JSON `null` represents SQL NULL. An empty string is a value.

```json
{
  "label_activity": {
    "columns": ["label_id", "release_count", "track_count", "largest_release_id"],
    "rows": [
      ["L1", 2, 6, "R1"],
      ["L2", 0, 0, null],
      ["L3", 1, 3, "R2"],
      ["L4", 1, 0, "R0"]
    ]
  }
}
```

### Run this check

From the repository root, run the following after reviewing the SQL above. It exercises the inline example in memory using the locked dependencies. It does not launch Airbyte or dbt.

```bash
uv sync --frozen
.venv/bin/python - docs/training_tasks/02-analytics-dimensional-modeling.md <<'PY'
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

**Development.** Label L1 has two catalog numbers for R1, which contains three tracks. L2 has no releases. The report must retain both labels.

Use four independently generated hidden populations. The cases below describe behaviors to cover. Generate fresh values and keep actual held-out inputs private.

| Population | Construction | Required observation |
| --- | --- | --- |
| primary | Sample label IDs and include every release credit and track for each selected label. Include a label without credits. | Compare the complete directory key set and independently count releases and tracks by label. |
| resampled | Choose other labels, including repeated display names. Permute catalog numbers and reorder credits. | Name collisions preserve distinct label rows. Changing catalog numbers alone leaves the result unchanged. |
| counterfactual | Duplicate a release credit, share it with a second label, and tie release IDs R10 and R2 on track count. Give another label only zero-track releases. | Each label counts a shared track once. Text order puts R10 first on ties. A zero-track release remains eligible. |
| stress | Select one prolific label with many repeated credits and several high-track releases shared across labels. | Each label total equals the sum of track counts across its unique releases. A shared track contributes once to each credited label. |

### Mistakes the grader must catch

| Deliberate error | What changes on the example or controlled variant |
| --- | --- |
| Remove DISTINCT from the credit pairs. | L1 reports three releases and nine tracks instead of two and six. |
| Start the report from the credit table. | L2 disappears even though its directory row must be present. |
| Count all rows after the left join. | L2 reports one release instead of zero. |
| Discard releases that have no tracks. | L4 loses its only credited release R0 and its winner. |
| Reverse the release ID tiebreaker. | L1 picks R2 instead of R1, although both have three tracks. |

For each required error, execute the incorrect implementation and confirm that the intended check rejects it. Regenerate indistinguishable fixtures. Compilation failures alone do not prove semantic discrimination.

### Reward and release criteria

**Training reward** = `(results + modeling) / 2`. Use the [binary stage rules](README.md#binary-stage-rewards). Each stage must pass every applicable hidden check to earn 1.

| Stage | Earns 1 when |
| --- | --- |
| `results` | Every label has the expected distinct release count, track count and winning release. Repeated catalog credits leave the result unchanged. Zero-track and uncredited labels have the specified winners or NULLs. |
| `modeling` | The report includes the declared columns and exactly one row for every directory ID. Check for missing, extra, NULL and duplicate keys, including labels sharing a name. |

**Example.** The model has the correct grain and columns but counts a repeated credit twice. Results fail and modeling passes, so the reward is **½**.

Run the value comparison and the key checks independently. A query-only assignment with no separate modeling requirements uses `[results]`. For a star schema, include every declared key and relationship in `modeling`.

### Acceptance tests to add

Create `tests/test_mb_label_activity.py` for the generator. For runtime changes, add corresponding integration tests in ELT-Environment. These are planned tests.

- [ ] Adding a repeated catalog credit leaves counts and the winner unchanged.
- [ ] A label without credits gets zero counts and NULL winner. A label with only zero-track releases gets a real release ID.
- [ ] An uncredited label sharing its name with an active one remains a separate row.
- [ ] The fixture and independent expected rows above agree. Repeated generation with the same seed preserves IDs and answers.
- [ ] The trusted submission passes every required hidden check. The incomplete loader fails EL. No private files appear in the solver workspace.
- [ ] Assign related sources, sibling tasks and equivalent implementations to a single split. Check overlap against held-out benchmarks before release.

## 5. Expand the family

Start from one label per release. Add duplicate credits, then multiple labels, then empty and zero-track releases. Keep the unit of credit explicit at every level.

| Variant | Change to the public contract | Shortcut to reject |
| --- | --- | --- |
| Fractional ownership | Divide each release’s track count equally across its distinct credited labels. State the required rounding rule. | Using catalog count as the ownership denominator. |
| Recording coverage | Add recording IDs to tracks and count unique recordings across all releases of each label. | Adding per-release unique counts when recordings appear on multiple releases. |
| Yearly activity | Add release dates, require one row per label and requested year, and apply the winner rule within year. | Dropping quiet years or reusing the all-time winner. |
