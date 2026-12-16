# 15 · Separate splits and remove duplicate tasks

[Training plan](README.md) · [Source profiles](09-source-profiling.md) · [Recipe generation](10-task-recipe-generation.md) · [Selection](14-deterministic-selection.md)

A product can appear in the quality and CDC workloads. Keep every representation of that product on the same side of the train/validation split. A quality report and a stateful replay may teach different skills. Ten random samples of the same quality report still count as one problem.

This is the proposed training policy. The current [EL/T selector](../../src/elt_taskgen/corpus/selection.py) keeps the first eligible task ID per family and cluster before assigning splits. Implement a separate batch path for these tickets. Keep existing manifests and historical split assignments intact.

## Identities to freeze

Use [the corpus hash convention](17-corpus-generation.md) for `H`. Persist the inputs, version and digest of each mapping privately.

| Field | Meaning | Rule |
| --- | --- | --- |
| Inventory `split_group` | A source lineage hint such as `bird_craftbeer` | Normalize aliases and reconcile mirrors across repositories. This alone cannot identify a trainable unit. |
| `source_split_groups` | Connected groups of real entities needed by this candidate | Each group has one immutable assignment. Every group used by an attempt must have the same assignment. |
| `family_id` | A set of equivalent business requirements | Use `pool__<semantic digest>` in the training manifest. Keep original source family and pool provenance unchanged. All siblings share a cluster. |
| Candidate `split_group` | The connected component of related semantic requirements | Assign before generating any population. All variants inherit the same side. |
| `cluster_id` | One component of exact and near-duplicate candidates across the entire pool | Select at most one member across all eight categories. Freeze the mapping before calibration. |

Keep these fields in private sidecars. Respect [TaskIR and PoolSelection naming rules](../../src/elt_taskgen/models.py). Existing source-specific `TaskIR.family_id` and `TaskIR.cluster_id` remain available to their original checks. Keep the new component assignments outside the candidate hash to avoid a circular dependency.

## 1. Protect evaluation sources

1. Freeze a list of protected benchmarks, releases, public worked examples and prior corpus manifests. Index the six first-wave sources alongside available fingerprints for the five existing pools. Record coverage and gaps by revision and namespace. Block training admission if a required protected index is missing.
2. Route both BIRD mirrors, TPC-H and NOAA to evaluation-only storage under the [source policy](data-sources.md). Design-only sources remain excluded. Require recorded approval for training inputs, including conditional sources and components within a mirror. Reserve the public OpenAlex fixture and its records. Never reuse benchmark questions, solutions, public example outputs or hidden evaluation rows.
3. Require `ELT_TASKGEN_CONTAMINATION=enforce` and `ELT_TASKGEN_REQUIRE_FIREWALL=1` for release. Use [pipeline index preparation](../../src/elt_taskgen/pipeline/generation.py) and [ContaminationIndex](../../src/elt_taskgen/verification/contamination.py). Verify `coverage().is_firewall` and the required store manifest. The embedded name lists alone cannot satisfy this gate. One armed store cannot prove coverage of every benchmark.
4. Run `scan_pre(task, require=CoverageLevel.ARMED)` on the proposed task and `scan_post` with the same coverage requirement on the emitted package and answer key. Require both complete artifact inventories. Reject fatal collisions. Hold borderline cases until a recorded review resolves them. The reviewer records the colliding artifact, decision, rationale and applicable digests. Rerun after every material change.

Retain all existing fatal rules. An identical schema can trigger a fatal collision against an admitted different family. Count that as a capacity constraint and record it. Never rename a table or change family identity merely to pass the check.

## 2. Assign groups before sampling

Build two graphs from the profiled inputs and approved recipe catalog. Use sorted edges, connected components and stable canonical member keys. Set initial component IDs to `H("source-split", sorted_root_keys)` and `H("semantic-split", sorted_semantic_digests)`. Collapse repeated keys before sorting.

- **Source graph.** Use upstream namespace, entity type and stable business key, including composite key parts. Link duplicate representations, revisions, verified crosswalks and required parent, child, bridge or time-window records that carry answer information. Examples include shared flights and observations across BTS tickets, a product and its changes across OFF tasks, and a Wikidata item shared by OSM and Wikidata. Exclude a shared static lookup from these edges only when its digest and strictly non-answer-bearing role are reviewed. Missing identity evidence blocks that projection.
- **Semantic graph.** Encode the required source roles, dependency operations, grain, measure definitions, join and time rules, fault class, required behavior and output obligations in a normalized recipe record. Replace display labels, aliases and incidental parameter values with role names and types. Preserve semantic choices such as inclusive versus exclusive cutoff. Compute `H("obligation", normalized_recipe)` as the semantic digest. Ignore seed, scale, filenames, category label, paraphrase and mirror. Link equal digests across pools and declared solution-equivalent siblings. A different cutoff value alone does not create a new family.

For each component, call the existing `split_for_family(component_id, 0.10)`. Its SHA-256 bucket assigns validation below 100,000 of one million buckets and training otherwise. This targets 90/10 over independent groups. The realized row and task proportions can differ. Inherit existing locked assignments first. Quarantine conflicting or protected components.

A candidate inherits its semantic group's side and may sample only complete source components on that side. Keep development, primary, resampled, counterfactual and stress populations together. Keep public development records separate from hidden records. Validate every realized root, dependency and simulated event against the frozen map. When a giant connected component leaves insufficient independent data, report a shortfall. Seek a genuinely independent projection or source.

**OFF pilot.** Reuse the product's stable key across quality and CDC inputs. If the reconciliation family hashes to validation, use validation-side product groups for its smoke test. Keep the training slot open. Changing a seed until the family lands in training would compromise the holdout.

## 3. Cluster before choosing winners

Compare all viable candidates in one frozen batch with one another and prior releases. At 1,000 candidates there are 499,500 unordered internal pairs. Cache fingerprints once, then evaluate every pair for this pilot.

- Join equal semantic digests, equal training family IDs and verified equivalent solutions. Add an edge when **both** source-schema and mart-plan Jaccard scores are at least 0.85. Use [schema_shape_tokens and mart_plan_tokens](../../src/elt_taskgen/verification/filters.py) and the [configured minimum combiner](../../config/filters.yaml). For each token set pair test `100 × intersection_size >= 85 × union_size`. Two empty sets match. Preserve full scores for review.
- Inspect operational obligations separately, including the canonical fault schedule, permitted writes and required observations. Group equivalent runs even when wrappers differ. Record the effect of a failure relative to each checkpoint, ignoring only absolute clock dates. Compare all five populations using [canonical relation fingerprints](../../src/elt_taskgen/verification/canonical_fingerprint.py) and the stable root index. Hold unexpected shared task-bearing inputs across splits even if SQL differs.
- Compute transitive closure, including A–B–C chains. For each fresh component set `cluster_id = H("cluster", sorted_candidate_ids)`. If any edge bridges train and validation, quarantine the affected component before calibration. Never use difficulty or candidate order to determine its split.

Record the candidate graph in a batch staging area before first-wins intake can discard harder siblings. Run existing admission checks on the proposed representatives before publication. A prior released cluster consumes its slot. Defer within-cluster ranking to [14](14-deterministic-selection.md). Count distinct eligible clusters per category and globally. Eight core examples and their paraphrases cannot fill 100 slots. New tasks need different verified obligations and enough eligible independent clusters.

## 4. Append safely and test

Publish the private assignment ledger atomically under the corpus coordinator lock. Store group and cluster memberships, split, edge reasons, prior release references, benchmark coverage, review receipts, rejected IDs and input digests. A repeat must yield identical assignments. On append, keep the old ID and split for an existing component. If a new edge connects two frozen components, hold the bridge and flag affected releases for review. Rebuilding a connected component that changes existing assignments requires a new version and revalidation.

Add tests alongside [contamination coverage](../../tests/test_contamination_coverage.py), [batch filters](../../tests/test_filters_batch.py) and [corpus selection](../../tests/test_corpus.py).

- [ ] Shuffled discovery order and parallel workers produce identical component maps.
- [ ] Mirrors, renamed tasks, changes of seed and cross-category equivalents cannot inflate corpus size.
- [ ] Exactly 0.85 on both similarities creates an edge. A lower score on either fails that similarity rule.
- [ ] No selected training root, family, cluster or semantic group occurs in validation or a protected example.
- [ ] Unarmed coverage, absent protected stores, a stale review or a new cross-split bridge blocks publication of affected candidates.
- [ ] Simultaneous appends cannot select two members of one cluster. Insufficient independent tasks produce a visible shortfall.
