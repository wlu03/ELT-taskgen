# 09 · Source profiling and reproducible sampling

[Implementation index](README.md) · [Source catalog](data-sources.md) · [Reader and registration guide](adding-a-data-loader.md) · [Recipe generation](10-task-recipe-generation.md)

**Deliverable.** Given an immutable local snapshot and a proposed projection, produce a private profile that proves which rows, keys and relationships a recipe can use. A second pass materializes bounded populations after split assignment. A failed check must identify the source, projection and reason before the generator pays for a model run.

**Current boundary.** The [inventory](../../examples/huggingface/sources.json) lists 20 repositories and 47 example paths. Only OpenAlex has an example byte digest and a [development loader](../../examples/huggingface/load_openalex.py). Its 140 public works stay outside the training and evaluation pools. This document proposes the production flow. Physical column mappings, usage decisions and yields for the other projections still need evidence.

## Freeze inputs before sampling

1. Resolve a catalog code to a pinned revision, choose a bounded scope and enumerate **every** object required for that scope, including parent tables and preceding time partitions. Store sorted relative paths, exact byte lengths and SHA-256 hashes in a reviewed manifest. Hash compressed bytes before opening an archive and hash selected members separately. Use [the repository hash helpers](../../src/elt_taskgen/provenance.py). Reject path escapes, symlinks, unexpected members and incomplete shard sequences.
2. For each upstream component record its publisher, license evidence locator and digest, review decision, permitted uses and splits, allowed columns, attribution and redistribution conditions. Review training, evaluation and packaging separately. Enforce the intersection across inputs. An absent decision or incompatible components block that use. An uploader tag or first-wave designation supplies no approval.
3. Fetch and verify objects once, outside task execution. Profile read-only local inputs with the reader and dependency versions pinned. Reject unexpected names, types or missing partitions until a revised mapping is reviewed. Store aggregate evidence privately. Exclude unused text, user identifiers and fields containing solved outputs.
4. Validate the projected scope completely. File previews and sampling can discover possible keys, but eligibility requires the checks below on every selected group. Record the scope explicitly so a shard-level statistic never becomes a whole-dataset claim.

## Profile contract

Build a strict, versioned private record, proposed as `source-profile-v1`. Use [chapter 17](17-corpus-generation.md) for canonical hashing and run identity. Store the following logical fields in `profile.json` or reference immutable sidecars by digest.

| Field | Required content |
| --- | --- |
| `source_id`, `revision`, `objects` | Stable source identity, upstream snapshot, sorted complete file manifest and its digest |
| `review`, `scope` | Review evidence, approved operations, selected partitions, filters, units and time boundaries |
| `projection_digest`, `bindings` | Digest of the versioned projection definition and reader. Bind each logical role to a physical field or named derivation, logical type, null rules, transformation and origin (observed or simulated). |
| `tables` | Row count, column order, type, NULL and blank counts, distinct counts, extrema, parse failures, declared grain and key violations |
| `relationships` | Ordered key tuples, required flag, parent uniqueness, orphan count, zero-child parent count and fan-out histogram |
| `roots` | Digest of the private index of typed root keys, stable source locators, required related records, group row counts, split evidence inputs and available edge cases |
| `capabilities`, `problems` | Each capability paired with its query digest, observed counts and pass condition. Include explicit rejection reasons and missing evidence. |

Compute `profile_digest` over the canonical record excluding the digest itself, volatile timestamps and absolute paths. Bind the review and reader hashes. Store the resulting split assignment separately to avoid a circular hash dependency. Recompute inputs when reusing any cached profile. Carry the profile and projection receipts into [source provenance](../../src/elt_taskgen/provenance.py) alongside the existing catalog and intake evidence.

For each candidate key require zero NULL components and zero groups with multiplicity above one. For each relationship, first verify matching types and parent uniqueness. Then count unmatched child tuples with an anti-join. Required links allow zero. Record unmatched optional links and preserve them. Check products of join multiplicities before materializing a bridge. Preserve legitimate repeated rows.

For example, this query must return no rows on a prepared delivery fixture. A repeated product code is legal.

```sql
SELECT batch_id, row_no, count(*) AS copies
FROM deliveries
GROUP BY batch_id, row_no
HAVING batch_id IS NULL OR row_no IS NULL OR count(*) > 1
```

## Source-specific qualification

These are **proposed logical projections**. Locate and inspect the physical fields in the pinned files before adopting their aliases. The [source inventory](data-sources.md) has the file links.

| First wave | Root, evidence and limits |
| --- | --- |
| OFF · [quality](04-data-quality-reconciliation.md), [incremental](05-incremental-cdc-streaming.md) | One product code within a product family and snapshot. Verify exact textual round trips, missing codes and duplicate groups. Keep food, beauty and pet food separate. Generate delivery controls, retries, clocks and deletes privately. |
| BTS · [elt](01-end-to-end-elt.md), [orchestration](06-orchestration-recovery.md) | Select airport-days with stable flight IDs. Preserve optional station mappings, UTC timestamps and readings through the preceding 90 minutes, crossing midnight if needed. Drop joined weather columns. Generate job state independently. |
| MB · [analytics](02-analytics-dimensional-modeling.md) | Start with labels, retain shared releases, repeated label credits and all tracks via media. Verify track occurrence IDs. Keep labels with zero credits. Check dump and database schema compatibility before restoring. |
| OA · [dbt_repair](03-dbt-debugging-maintenance.md) | Define a closed cohort of work IDs and publication years. Verify integer citation counts, a tied cutoff and a short year across test cases. Preserve complete ties. Track update partitions separately from publication years. |
| OSM · [optimization](07-performance-storage.md) | Select item IDs with complete object and page links. Distinguish object type plus ID and project-qualified page keys. Measure multiplicities and verify both balanced and skewed cohorts before benchmarking. |
| WD · [governance](08-governance-lineage.md) | Select non-person items with complete property claim groups and stable statement IDs. Verify timestamps or label simulated times explicitly. Retain winning-claim evidence and generate an independent publication policy. |

### Remaining catalog

| Disposition | Required next step |
| --- | --- |
| Conditional | **WIKT** verify language, entry and sense identity. **CN** verify directed multilingual assertion links. **NYC** identify raw trip grain and validate zones against a reviewed release. **AMZ** match category metadata to reviews by parent product. **SO** close question and answer groups across shards. **DBLP** preserve author order and check OpenAlex overlap. **GH** reconcile sample and full repository IDs without inventing history. Each needs a reviewed scope before promotion. |
| Evaluation only | **BIRD** and **BIRDD** share craftbeer roots. Exclude benchmark questions and solutions. **TPCH** use one scale and representation with all required lineitem shards. **NOAA** preserve station identifiers, missing-value sentinels and quality flags. Keep these probes isolated from training and training selection. |
| Design only | **CBDB** choose one dated archive. **FW** restrict designs to document and crawl IDs. **IMDB** keep designs within titles, names and principals. Do not schedule these inputs. |

### Existing pools

Keep the [catalog](../../config/sources.yaml), [adapters](../../src/elt_taskgen/adapters) and historical manifest receipts intact. For **dbt/Fivetran** validate the compiled manifest graph and pinned package. For **dlt** verify the admitted connector inventory and exclusions. For **SynSQL** profile only schema input and retain the answer leak guard. For **SchemaPile** preserve each record's license evidence and parse the reviewed DDL. Mark generated rows as synthetic. For **WikiDBs** preserve CSV values, directory selector, family mapping and key evidence. The ELT-Bench anchor remains measurement-only.

## Select complete groups

Apply [split isolation](15-deduplication-contamination.md) before sampling. The catalog namespace helps match mirrors. Use only `source_split_groups` assigned to the same side as the semantic `split_group` and the requested split. Reuse shared lookups solely under the recorded digest exception. Reserve public examples separately.

For each binding, order eligible roots by `H("root", seed, binding_id, typed_root_key)` then canonical key. Use seed 42 for the proposed pilot. Preserve the source locator for each occurrence. Expand a chosen root to include its required parents, children, bridges and context. Deduplicate references by source occurrence identity while preserving true source duplicates. Reject cross-split dependencies. Overlapping groups must stay together.

Before opening data, require explicit ceilings on input bytes, decompressed bytes, rows, temporary disk, memory and execution time. Respect the [100,000-row ceiling per report](16-verifier-architecture.md). A deterministic row or byte cap may skip a whole group with a recorded reason. Never truncate a group. A worker timeout or resource failure invalidates the run. Never select whichever groups happened to finish first. Return a shortfall if insufficient complete groups remain.

## Open Food Facts pilot

For [off_load_quality](04-data-quality-reconciliation.md) begin by reviewing [food.parquet](https://huggingface.co/datasets/openfoodfacts/product-database/blob/b16727180f905e07ba7d828081d402c5f856b77c/food.parquet). Verify a textual code field before mapping it to `product_code`. Reject lossy conversions. For the controlled pilot choose 128 distinct, nonblank singleton codes after the declared trimming rule. Record excluded multiplicities and unused reserves. The sizes below are proposed test budgets.

| Population | Construction and check |
| --- | --- |
| Development | Use four roots to build small visible batches with a repeated code, a blank and an empty control. |
| Primary | Allocate 49 roots. Build three clean batches of 16, freeze the independent controls, remove one row from the second batch and append root 49 to the third. Include one missing code per batch. Expect 16, 15 and 17 received. |
| Resampled | Allocate 49 disjoint roots. Match the primary table totals with fresh batch IDs. Repeat a code across batches and shuffle the physical order without changing row numbers. |
| Counterfactual | Use synthetic rows to preserve a batch total while substituting a space-padded duplicate. Include a positive control with no deliveries, a pair differing by letter case and another differing by leading zeros. |
| Stress | Generate 999 copies of one code and one NULL, then a separate all-blank batch. Require one acceptance in the first batch and none in the second. |

Keep 26 roots unused. Assign row IDs before mutations. Append extras with fresh IDs and retain gaps after omissions. Compare ingestion against actual deliveries after mutations. Keep the pre-mutation expectation in the PostgreSQL controls. Validate every CSV delivery against one control. Omit private mutation metadata from both streams.

## Handoff and acceptance

For each population record the candidate-derived seed, selected root digest, table counts, normalized row hashes, emitted file hashes and simulated changes. Bind them to the [candidate](10-task-recipe-generation.md). Create the [typed objects](../../src/elt_taskgen/models.py) and run [population validation](../../src/elt_taskgen/generation/populations.py). For literal rows independently compare primary and resampled counts per table because both declared scale maps can be empty.

- [ ] Two offline builds with permuted file enumeration and different worker counts reproduce the same receipts.
- [ ] Changed bytes, a missing child shard, unknown units, duplicate required keys and an unauthorized split each block the affected projection.
- [ ] Round-trip leading zeros, case, whitespace, NULLs, optional references and repeated bridge rows through the intended services.
- [ ] Run the reference and an independent scan of each batch. Verify all expected fault cases and ensure no private receipt reaches the solver.

If source approval or a mapping is missing, continue on synthetic fixtures and record the real projection as blocked. Keep synthetic checks outside measured real-data counts.
