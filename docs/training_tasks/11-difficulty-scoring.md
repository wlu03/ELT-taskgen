# 11 · Structural difficulty by task family

[Training guides](README.md) · [Recipe generation](10-task-recipe-generation.md) · [Mutation tests](12-mutation-generation.md) · [Calibration](13-empirical-calibration.md) · [Selection](14-deterministic-selection.md)

**Proposed pilot rule.** Six of eight verified features qualify a candidate for difficulty calibration. This threshold measures the reasoning and execution cases the task exercises. Only a frozen solver campaign can establish measured hardness. The [binary stage reward](README.md#binary-stage-rewards) stays independent of this score.

## Scoring contract

Implement the new scorer beside [structural difficulty](../../src/elt_taskgen/corpus/difficulty.py) as `src/elt_taskgen/corpus/training_difficulty.py`. Preserve the original EL/T measurements and [band definitions](../../src/elt_taskgen/corpus/selection.py). Use a separate private record for this pilot.

1. Register exactly one ordered profile for each `(category, recipe_id, mode, profile_version)` before generation. Set `mode` from the recipe’s `evaluation` field. Each profile has eight fixed predicates, F1 through F8. Refuse unregistered combinations. Never choose the best-scoring profile after inspecting results.
2. Evaluate predicates using the published task contract, private input rows, trusted reference and required execution traces. A feature must affect a graded result, a required action or a measured workload. An unchanged correct result under a controlled input change can also count when a specific wrong implementation fails. A column name, a SQL token or an unused relationship is insufficient.
3. For semantic features, identify a hidden case satisfying the predicate and verify its effect with a focused wrong implementation or controlled input change. Record the specific difference. For operational features require a trusted run trace or exact input statistic as specified. Keep the [mandatory mutation checks](12-mutation-generation.md) independent. Failure to catch a required defect disqualifies the candidate even at eight hits.
4. Count each predicate once across all hidden populations. Record the first witness ordered by population (primary, resampled, counterfactual, stress), case ID and canonical key. A known absence scores 0. A missing probe, unavailable runner or invalid evidence blocks scoring. Never shrink the denominator or count the development example.
5. Seal `candidate_id`, category, recipe, mode, profile version and digest, input and reference digests, eight ordered Boolean results with evidence references, `feature_hits` and the decision before agent attempts. Changing any bound input requires recomputation. Use `feature_hits >= 6` for eligibility and `feature_hits / 8` for display.

## Fixed profiles for the worked tasks

Each table pairs two independent features per line to keep all eight checks visible. Apply the semantics of the linked ticket, including its time, ID and NULL conventions. Each example needs fresh held-out records that exercise the selected checks.

### [01 · End-to-end ELT](01-end-to-end-elt.md)

`elt` · `departure_weather_v1` · `combined`

| ID | Predicate | ID | Predicate |
| --- | --- | --- | --- |
| F1 | A winning observation arrives after page one of the REST feed. | F5 | Two eligible readings tie for latest time with distinct IDs and temperatures. |
| F2 | Two origins sharing a station contribute to distinct daily groups. | F6 | A flight with no airport mapping must survive with NULL observation. |
| F3 | A future reading is closer than the winning past reading. | F7 | A mapped flight has readings but all are too old. |
| F4 | A reading exactly at the lower age limit wins. | F8 | One airport-day mixes matched and unmatched flights with a nonzero matched mean. |

### [02 · Analytics and dimensional modeling](02-analytics-dimensional-modeling.md)

`analytics` · `label_activity_v1` · `combined`

| ID | Predicate | ID | Predicate |
| --- | --- | --- | --- |
| F1 | Two labels share a release with tracks. | F5 | A credited label has only zero-track releases and a real winner. |
| F2 | A label-release pair repeats under two catalog numbers. | F6 | Two credited releases tie for the largest track count. |
| F3 | Two different directory IDs share a name. | F7 | A label has at least two releases with unequal positive track counts. |
| F4 | A directory label has no credits and requires a NULL winner. | F8 | A release has at least two tracks, so counting joined rows inflates release count. |

### [03 · dbt debugging](03-dbt-debugging-maintenance.md)

`dbt_repair` · `annual_top_works_v1` · `seeded_regression`

| ID | Predicate | ID | Predicate |
| --- | --- | --- | --- |
| F1 | The starter compiles but selects a wrong top-20 work. | F5 | A year has 1–19 works and must retain every one. |
| F2 | Reordering identical inputs changes starter membership or position. | F6 | Two years contain candidates that a global top 20 would omit in one year. |
| F3 | Equal citation counts straddle positions 20 and 21. | F7 | An excluded work has positive citations that affect annual totals. |
| F4 | Text and numeric suffix ordering disagree among tied candidates. | F8 | Two tied works inside the cutoff need distinct consecutive positions. |

Test the starter on fixed permutations. The known repair must pass them all. Maintain the scoped single-table admission rule from [guide 10](10-task-recipe-generation.md).

### [04 · Data quality and reconciliation](04-data-quality-reconciliation.md)

`quality` · `delivery_controls_v1` · `combined`

| ID | Predicate | ID | Predicate |
| --- | --- | --- | --- |
| F1 | Unequal raw codes within a batch become equal nonempty codes after trimming. | F5 | Keeping the last occurrence changes the accepted row but preserves batch counts. |
| F2 | Both NULL and a spaces-only code must be missing. | F6 | The same nonempty code is accepted independently in two batches. |
| F3 | Two distinct accepted digit strings in one batch represent the same integer. | F7 | A positive control has zero received rows and a negative difference. |
| F4 | Two accepted codes in one batch differ only by ASCII case. | F8 | A batch has zero difference despite at least one rejected record. |

**Pilot test vector.** The guide 04 synthetic fixture provides all eight data conditions. In F1, A3 repeats A1. F3 compares A1 with A2. F5 switches A1 and A3 while preserving the totals. F7 requires B to report −5, and F8 requires A to report 0 despite two rejected rows. The [executable test](12-mutation-generation.md) checks eight incorrect implementations in F1–F8 order. Use this as an extractor unit test. The public fixture cannot qualify a training task or establish how often agents solve it.

### [05 · Incremental loading](05-incremental-cdc-streaming.md)

`incremental` · `catalog_at_batch_v1` · `history_snapshot`

| ID | Predicate | ID | Predicate |
| --- | --- | --- | --- |
| F1 | Two receipts for a product produce different winners at different prefixes. | F5 | An upsert with NULL grade is live. |
| F2 | A later delivery has an older effective time and loses. | F6 | An empty batch must carry forward a previously seen key. |
| F3 | Equal effective times produce different winners under numeric and text event ordering. | F7 | A delete wins and is followed by a newer restoring upsert. |
| F4 | Repeated logical ID in a later batch makes last-receipt deduplication erase an earlier winning record. | F8 | A stale change arrives after a delete and must leave the tombstone intact. |

### [06 · Orchestration and recovery](06-orchestration-recovery.md)

`orchestration` · `selective_backfill_v1` · `repair_plan`

| ID | Predicate | ID | Predicate |
| --- | --- | --- | --- |
| F1 | A failed day has a matching count but still requires repair. | F5 | A healthy day between damaged days must be skipped in run order. |
| F2 | A failed day also has a count mismatch and failure takes precedence. | F6 | An unrequested day between requested dates contains source data. |
| F3 | A missing partition has no flights and must still be scheduled. | F7 | A healthy requested zero-flight day must remain healthy. |
| F4 | A completed day has a stale count. | F8 | A nonempty all-healthy request needs an empty plan and nonempty corrected totals. |

### [07 · Performance and storage](07-performance-storage.md)

`optimization` · `linked_place_counts_v1` · `timed_regression`

| ID | Predicate | ID | Predicate |
| --- | --- | --- | --- |
| F1 | The same numeric object ID occurs under two types for one place. | F5 | At least one place has neither type of link. |
| F2 | An exact object link repeats within one place. | F6 | Both a page-only and an object-only place occur. |
| F3 | An exact page link repeats within one place. | F7 | The top 1% of places by raw links account for at least half the links in the skewed workload. |
| F4 | One place has at least two distinct objects and two distinct pages. | F8 | The baseline left-join row count reaches at least 10 times the input row count on one timed workload. |

For F7 use at least 100 places and the largest `ceil(place_count / 100)` groups, breaking ties by ascending `qid`. For F8 sum `max(1, objects) * max(1, pages)` per place using raw counts. Divide by the sum of all three input table sizes. Compare thresholds by integer cross multiplication. Record these statistics without executing a potentially oversized join. The independent timing and baseline checks in guide 07 remain mandatory even if the first six features pass.

### [08 · Governance and lineage](08-governance-lineage.md)

`governance` · `approved_attribute_lineage_v1` · `policy_output`

| ID | Predicate | ID | Predicate |
| --- | --- | --- | --- |
| F1 | A blocked property has a non-NULL value. | F5 | An allowed empty string wins. |
| F2 | A property without a policy has a non-NULL value. | F6 | An allowed key has only NULL values and must be absent. |
| F3 | A newer NULL must yield to an older non-NULL value. | F7 | The winning value also occurs on a different claim for the same key. |
| F4 | Text and numeric ID ordering disagree for the latest tied claims. | F8 | Switching an allowed property to blocked with statements fixed removes keys from both reports. |

## Variant profiles

For each variant, register a separate evaluation mode and explicitly expand the following edits to eight predicates. Inherit only predicates that the variant's public contract still requires. Disable a variant until it has an executor, independent oracle, positive and negative fixtures, and evidence for every probe. The 100-task live target requires `live_cdc` and `live_recovery` where specified. Static examples cannot fill those slots.

| Variant | Fixed edits to the corresponding profile |
| --- | --- |
| 04 · Detection alone | Replace F7 by two distinct duplicates of one valid code, both flagged. Replace F8 by a shuffled input where physical first differs from the smallest row number. |
| 04 · `cleanup` | Replace F7 by two distinct invalid reasons requiring distinct quarantine actions. Replace F8 by an unmodified clean batch whose retained rows and values must match exactly. |
| 05 · `live_cdc` | Keep F1–F3, F5, F7 and F8 on persisted snapshots. Replace F4 by replay of a committed nonempty delivery leaving state and committed effects unchanged. Replace F6 by an interrupted commit followed by restart from the valid cursor and convergence to the reference. |
| 06 · `live_recovery` | Keep F1, F3, F4 and F7 on actual repair decisions. Replace F2 by a failure before commit followed by a successful retry without partial writes. Replace F5 by an intervening healthy partition with verified zero writes. Replace F6 by an out-of-scope partition protected through retry. Replace F8 by interruption after commit before acknowledgement, then successful restart and repeat with no duplicate effects. |
| 07 · Storage on the same link model | Replace F7 by a declared predicate selecting at most 10% of nonempty partitions from at least 20. Replace F8 by a baseline scan of at least five times the qualifying partition bytes, from trusted engine counters. |
| 08 · Access enforcement on the same feed | Replace F6 by a read that succeeds for the publishing role and is denied for the restricted role. Replace F8 by policy revocation with a denied follow-up read and a corresponding audit entry. Use synthetic protected values. |

A load-only, unrelated query or structural refactor with different deliverables needs its own eight applicable predicates and test fixtures before entering the hard pool. Such tasks can still use [binary stage grading](README.md#binary-stage-rewards) independently of hard selection.

## Admission tests

- Replay identical evidence with shuffled input files. Require identical ordered feature bits, witnesses and digest. Preserve explicitly ordered deliveries and starter permutations.
- Five hits stop before calibration. Six pass the structural screen. Duplicating a witness, adding an unused column or renaming a model cannot increase hits.
- Run at least one positive case and one near miss per predicate. For example, move the winning observation one second outside the 90-minute boundary and require F4 in 01 to turn off when no other case satisfies it.
- Check all eight pilot conditions with the [guide 12 smoke test](12-mutation-generation.md). Test 05 and 06 static outputs without live traces and reject any attempt to label them live. The tiny 07 example alone cannot verify timed difficulty.
- With the same six-hit candidate, 0 of 20 full solves goes to feasibility review, 1–6 qualify empirically and 7–20 miss the hard band. Incomplete or stale trials block selection. See [calibration](13-empirical-calibration.md) for the frozen trial protocol.

All cutoffs here are pilot choices. Measure how often different feature counts predict full solves on a separate development pilot. Freeze revisions before selecting a corpus and never tune thresholds on held-out evaluation results.
