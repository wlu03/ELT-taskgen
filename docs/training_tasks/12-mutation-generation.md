# 12 · Mutation generation and verifier validation

[Training guides](README.md) · [Recipes](10-task-recipe-generation.md) · [Difficulty](11-difficulty-scoring.md) · [Verifier design](16-verifier-architecture.md) · [Run contract](17-corpus-generation.md)

Before calibrating a task, demonstrate that its verifier accepts two correct solutions and rejects every required, plausible mistake for the intended reason. **Mutation testing validates a task. It contributes no extra reward or solver attempts.** This is a proposed authoring step. The pilot check below runs today.

## What to implement

- **Witness data** is a small set of input records or events that makes a bug observable. Preserve the published business rules. For example, two delivered codes become equal only after trimming. Label injected records and synthetic controls in the private provenance log.
- **A mutant** is an executable alternative with one deliberate mistake. Hold the inputs and everything else constant. A check catches a mutant only when its required stage fails on the named evidence. An unrelated failure, invalid SQL or a timeout proves nothing about the targeted bug.
- **Positive controls** include the trusted implementation and an independently written valid alternative. Both must pass all declared stages. Compare the trusted expected results against an independent calculation before freezing them. Avoid sharing faulty SQL, ordering helpers or business-rule functions between oracles.

### Existing integration points

For SQL cases, register the plan and mutation builder in the [opt-in training registry](10-task-recipe-generation.md), following the [current registry interface](../../src/elt_taskgen/generation/recipe_registry.py). Reuse [`RecipeFamily`](../../src/elt_taskgen/generation/recipe_admission.py) for supported single-output plans. Its `cases` method emits structured attack directives. Its `certify` method already runs the plan and variants on counterfactual rows. Retain [attack fidelity checks](../../src/elt_taskgen/verification/attacks.py) so a requested change must actually occur.

For multiple outputs, build the final dependency graph before freezing [reference results](../../src/elt_taskgen/reference/gold.py). Replace one operation, rebuild all downstream models and run the same stage checks used for a submitted project. A local mart difference alone cannot validate the final stage results. Add a separate author-side runner for changes to load plans, persistent state, jobs or timing. Keep such cases out of the SQL directive parser.

## Required cases by category

Use every mistake in the linked guide for its worked recipe. The table gives representative stable variant names and the smallest useful witnesses. Extend the catalog before enabling a new stage. Include a failure for every stage, even when a previous stage is a prerequisite.

| Category | Deliberate change | Witness and required rejection |
| --- | --- | --- |
| [`elt`](01-end-to-end-elt.md#mistakes-the-grader-must-catch) | `skip_observations`, `nearest_any_time` | Omit a populated stream to fail ingestion. Separately load all streams and choose a future reading closer than the eligible past reading to fail transformation. |
| [`analytics`](02-analytics-dimensional-modeling.md#mistakes-the-grader-must-catch) | `count_credits`, `omit_inactive` | Repeat a label credit under another catalog number. Inflated counts fail results. An absent inactive label fails modeling. |
| [`dbt_repair`](03-dbt-debugging-maintenance.md#mistakes-the-grader-must-catch) | `numeric_tie`, `totals_after_limit` | Place W10 and W2 across a tied cutoff. A numeric sort fails the fix. Computing annual totals from 20 of 23 works fails regression. Verify the starter actually exhibits the defect. |
| [`quality`](04-data-quality-reconciliation.md#mistakes-the-grader-must-catch) | `keep_last`, `count_outer_row` | A swapped duplicate winner fails detection while batch totals stay correct. A phantom delivery for an empty batch fails reconciliation. |
| [`incremental`](05-incremental-cdc-streaming.md#mistakes-the-grader-must-catch) | `arrival_wins`, `omit_empty_batch` | A stale late update must lose. An empty delivery must retain the previous catalog. Either discrepancy fails the single historical state stage. |
| [`orchestration`](06-orchestration-recovery.md#mistakes-the-grader-must-catch) | `mismatches_only`, `count_outer_row` | A failed day with matching counts must still enter the plan. A requested day with no flights must have zero departures. |
| [`optimization`](07-performance-storage.md#mistakes-the-grader-must-catch) | `numeric_id_only`, `unchanged_baseline` | Node 7 and way 7 must count separately. The unchanged slow starter must pass correctness and miss the calibrated speed target. Unstable timings invalidate the trial. |
| [`governance`](08-governance-lineage.md#mistakes-the-grader-must-catch) | `allow_unknown`, `discard_empty`, `trace_by_value` | Check an unknown property, an allowed empty value and two equal values from different claims. Require policy, correctness and lineage failures respectively. |

**Additional variants.** For remediation, deliberately change a valid row while correcting all bad rows. For live CDC, append a retried delivery twice and separately advance a cursor before a failed commit. Verify duplicate effects and missing state after restart. For live recovery, skip a job after restart, write a wrong count and rewrite a healthy partition with identical values in separate trials. Check scheduler records, persisted data and write history respectively. Snapshot answers cannot establish these failures.

## Pilot check for Open Food Facts

Start with the public synthetic `off_load_quality` fixture. The independent control count belongs to the planned delivery. Ingestion uses the observed row count after injection. The eight changes below are ordered by the [quality difficulty features](11-difficulty-scoring.md). They isolate detection and reconciliation, including mistakes that affect both. The second correct query uses row numbers to pick the winner.

Run from the repository root after `uv sync --frozen`. This smoke test uses exact substitutions on the reviewed example only. Production mutations should operate on typed plans.

```bash
.venv/bin/python - <<'PY'
from collections import Counter
import json
from pathlib import Path
import duckdb

doc = Path("docs/training_tasks/04-data-quality-reconciliation.md").read_text()
def block(lang):
    return doc.split("```" + lang + "\n", 1)[1].split("\n```", 1)[0]

gold = json.loads(block("json"))
sql = block("sql")
winner = "row_no = MIN(row_no) OVER (PARTITION BY batch_id, code)"
alternative = "ROW_NUMBER() OVER (PARTITION BY batch_id, code ORDER BY row_no) = 1"
numeric = "COALESCE(CAST(TRY_CAST(TRIM(product_code) AS INTEGER) AS VARCHAR), TRIM(product_code))"
global_first = "ROW_NUMBER() OVER (PARTITION BY code ORDER BY batch_id, row_no) = 1"
cases = [
    ("reference", None, None, (1, 1)),
    ("alternate", winner, alternative, (1, 1)),
    ("skip_trim", "TRIM(product_code)", "product_code", (0, 0)),
    ("ignore_missing", "WHEN code IS NULL", "WHEN code IS NULL AND FALSE", (0, 0)),
    ("cast_digits", "TRIM(product_code)", numeric, (0, 0)),
    ("fold_case", "TRIM(product_code)", "LOWER(TRIM(product_code))", (0, 0)),
    ("keep_last", "MIN(row_no)", "MAX(row_no)", (0, 1)),
    ("global_dedup", winner, global_first, (0, 0)),
    ("count_outer_row", "COUNT(d.row_no) AS received", "COUNT(*) AS received", (1, 0)),
    ("accepted_delta", "COUNT(d.row_no) - c.expected_rows",
     "COUNT(*) FILTER (WHERE d.status = 'accepted') - c.expected_rows", (1, 0)),
]
for name, src, dst, expected in cases:
    if src:
        assert sql.count(src) == 1, name
    with duckdb.connect(":memory:") as db:
        db.execute(sql.replace(src, dst) if src else sql)
        stages = []
        for model in ("row_disposition", "batch_balance"):
            result = db.execute(f"SELECT * FROM {model}")
            assert [c[0] for c in result.description] == gold[model]["columns"]
            stages.append(int(Counter(result.fetchall()) == Counter(map(tuple, gold[model]["rows"]))))
        assert tuple(stages) == expected, (name, stages)
        print(name, stages)
PY
```

## Admission and replay

1. Freeze variant IDs, targets and required checks before generating rows. Choose a deterministic witness order using `H` from [the run contract](17-corpus-generation.md), incorporating seed 42 for the pilot, the stable candidate specification, variant and construction index. Keep the population, split and source identities fixed.
2. Validate types, keys, relationships, boundary coverage and row limits after merging witnesses. Run both controls against every population. Give each required SQL mutant a targeted counterfactual check. Use the designated timed workloads or recorded event sequence for non-SQL evidence. An adverse result on an unrelated stage cannot replace the named check.
3. If a valid mutant survives because the input lacks a distinguishing case, try the next deterministic fixture construction before calibration. Use at most three constructions per candidate, indices 0 through 2. Rebuild gold and rerun the entire suite each time. The existing 32-binding search limit is separate. After exhaustion reject the candidate. Never silently drop or reclassify a required case.
4. Stop on oracle disagreement, broken execution, unstable results or changed pins. Preserve the evidence and investigate. Any change after calibration needs a new evidence set and fresh calibration.

Write `private/<candidate_id>/mutation-report.json` for each candidate. Include `candidate_id`, `recipe_id`, mode, suite version, digests of the reference, verifier and source, all construction attempts, and the final `mutation_pass`. Each case records the variant, population, input digest, realized change digest, targeted stage, expected and observed stage vectors, result digest and minimal differing key or event. Require all controls and all mandatory rejections on the **same final fixture set**.

Extend [admission tests](../../tests/test_recipe_admission.py) with a surviving mutant, a wrong-stage rejection, an invalid mutant, an equivalent correct rewrite, retry exhaustion and deterministic replay with shuffled enumeration. Test the exported solver tree for leaked witness labels, private rows, expected answers, reports, mutations and oracle code. Keep the intentionally broken starter visible only when requested by the ticket.
