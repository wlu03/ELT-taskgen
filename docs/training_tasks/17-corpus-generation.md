# 17 · Build a reproducible training corpus

[Roadmap](18-implementation-roadmap.md) · [Proposed configuration](training-plan.example.yaml) · [Task index](README.md) · [Selection](14-deterministic-selection.md)

**Delivery unit.** One task consists of one public ticket, one editable workspace, an immutable development setup and a private verifier with hidden inputs. A batch, mart, stage, replay, seed or trajectory never adds to the task count. Release the task manifest first. A later rollout job can generate many verified trajectories for each task.

The proposed `training-run-v1` pipeline is isolated from the existing [configured pipeline](../CONFIGURABLE_PIPELINE.md), [five-source input](../../src/elt_taskgen/ingest_manifest.py) and [EL/T release format](../TWO_STAGE_RLVR_CONTRACT.md). No new command is installed by these documents.

## Scope and limits

The [example configuration](training-plan.example.yaml) separates a **one-task quality pilot** from a **100-task training target**. Validate it strictly, reject duplicate YAML keys and unknown options, and require an exact match between registered category, mode, recipe, stages and runner. The first code in each `initial_sources` list corresponds to the worked guide. The remaining codes support the backlog, subject to verified bindings. Expand them only through a versioned configuration and new source review. The [recipe backlog](recipe-backlog.md) is a design inventory, not an allowlist.

| Category | Target | Initial candidate cap | Required execution |
| --- | ---: | ---: | --- |
| `elt` | 25 | 250 | Complete load and all reports |
| `analytics` | 20 | 200 | Analytical values and modeling constraints |
| `dbt_repair` | 15 | 150 | Failing starter and passing regression checks |
| `quality` | 10 | 100 | Row decisions and independent control totals |
| `incremental` | 10 | 100 | Persistent batches, duplicate delivery and restart |
| `orchestration` | 8 | 80 | Repair execution, correct partitions and untouched healthy state |
| `optimization` | 7 | 70 | Exact results and measured improvement on both workloads |
| `governance` | 5 | 50 | Published policy, values and lineage |
| **Total** | **100** | **1,000** | **Training only. Validation is held separately.** |

The full target reserves 18 places for live state or scheduler execution. A separate static pilot can use `history_snapshot` and `repair_plan`. Keep their names and records separate. If a required runner is unavailable, the corresponding production quota stays open.

## Proposed command boundary

Implement a new opt-in command group under [cli.py](../../src/elt_taskgen/cli.py). Each command consumes a plan and a workspace. The following names describe interfaces to build.

| Proposed command | Inputs and side effects |
| --- | --- |
| `training plan` | Validate the YAML, compute maximum counts, list missing locks and print the dependency graph. No download, model or warehouse call. |
| `training profile` | Consume reviewed local files, inspect schema and produce profile and split inputs. |
| `training build` | Freeze splits. Enumerate candidate bindings, render the private and public artifacts, generate reference evidence and run admission. Support `--pilot` to limit work to OFF. |
| `training calibrate` | Execute an explicitly budgeted campaign against the frozen admitted pool. Support `--resume` using sealed receipts. |
| `training select` | Read immutable evidence and write the ranked preview, coverage, reasons and shortfalls offline. |
| `training verify` | Recompute manifest digests, isolation, contamination, slot accounting, selection and reference replay. |
| `training release` | Publish locally to a new immutable version only after a complete verification. Never upload raw data or private answers to Git. |

Use one coordinating writer and bounded workers. Each command checks only its required inputs. `plan_only` must never advance to live execution automatically. A pure synthetic smoke run requires no private data or spending. Lock definitions for a new run are below.

| Lock | Required contents |
| --- | --- |
| Source manifest and reviews | All snapshots, object hashes, physical mappings, review receipts, permitted split and use, attribution and projection limits |
| Split manifest and protected index | Frozen source and semantic components, prior releases, protected corpus versions, coverage and review decisions |
| Recipe catalog | Versioned definitions, selectors, parameter domains, mutation suites, difficulty profiles and obligations |
| Runner manifest | Both Git revisions, Python and dependency lock hashes, OCI digests, dbt/connector versions, hardware class, resources, limits and checker versions |
| Solver manifest | Campaign settings, pinned models and harness, limits, cost schedule and authorized caps |

Supply lock files by relative path and SHA-256. The starter config's null values are deliberate. Profile requires source evidence. Build requires the resulting profiles, split, index, recipes and applicable runners. Calibration also requires solver and cost evidence. Store custom limits per projection. A proposed ceiling that stops a full-source scan requires a narrower complete projection or a revised resource plan. Never label a partial scan complete.

## Stable identity and artifacts

Use [canonical_json and sha256_hex](../../src/elt_taskgen/models.py#L38-L65). This Python definition is normative for v1.

```python
from elt_taskgen.models import canonical_json, sha256_hex

def H(domain, *parts):
    return sha256_hex(canonical_json(["elt-training-v1", domain, *parts]))

def seed63(domain, *parts):
    return int(H(domain, *parts)[:16], 16) & ((1 << 63) - 1)
```

Use UTF-8, sorted string keys, finite JSON, integer counts and explicit types for business keys. Represent decimals as canonical fixed-scale strings and UTC instants at the declared precision. Preserve textual IDs, case and significant whitespace. Sort unordered lists by canonical encoding. Preserve order for stages, columns, schedules and trial slots. Hash exact upstream files and emitted bytes with ordinary SHA-256. Exclude absolute paths, secrets, wall-clock times, worker IDs and billing from decision identities.

For each identity below call `H` with the given domain and **one object** containing the named fields. Store that exact object with its digest. Auxiliary ordering hashes explicitly shown with positional arguments elsewhere retain that order. An identifier may refer only to already computed data.

| ID and domain | Canonical contents |
| --- | --- |
| `plan_id` / `plan` | Validated configuration and immutable lock digests available at that phase. Seal the final input manifest before generation. |
| `binding_id` / `binding` | Category, recipe ID/version, mode, builder digest, profile and projection digests, semantic split group, field map and parameters |
| `candidate_id` / `candidate` | Binding ID, sorted selected root and source-component IDs, split, seed, public contract template digest, starter template digest, scenario parameters and fixture policy version |
| `content_hash` / `bundle` | Candidate ID, successful construction index, public file manifest, development and hidden data manifests, task IR digest, typed reference, verification spec, mutation and feature evidence core digests, and runner lock |
| `campaign_id` / `campaign` | Resolved roster, slot layout, harness, prompts, agent limits, common grading protocol, runtime lock and calibration policy |
| `decision_id` / `decision` | Sealed plan, sorted bundle and evidence digests, split and cluster ledgers, campaign ID, quotas and selector version |

Use `train__<candidate_id>` as the unique safe export task ID. Keep the guide's mnemonic as a separate display name. Resolve the export ID only after hashing templates with placeholders. Do not include a parent hash in the bytes that create it. In particular the [cluster ledger](15-deduplication-contamination.md), calibration results and timestamps live outside the candidate bundle. Keep the existing `TaskIR.content_hash()` separate from the new bundle digest.

For construction index `i` in 0–2, derive `seed63("population", seed, candidate_id, population_name, i)` and `seed63("mutation", seed, candidate_id, variant_id, i)`. Preserve fixed root assignments across retries. Derive `attempt_id = H("attempt", campaign_id, candidate_id, content_hash, slot, attempt_index)`. Save committed evidence via a same-filesystem temporary directory, verify every file, then rename under a lock. Identical retries are safe. Reject a same-ID write with a different digest.

## Run sequence and stop conditions

1. **Profile and partition.** Build [09](09-source-profiling.md) and [15](15-deduplication-contamination.md) inputs. Split connected groups before sampling. Preflight the count of compatible, independent obligations and the resource bounds. An upper bound below the target is an early capacity warning.
2. **Generate.** Follow [10](10-task-recipe-generation.md). Freeze scopes, order and candidate caps. Produce the five populations, starter and ticket before grading. Require [independent expected outputs](16-verifier-architecture.md), [mutation evidence](12-mutation-generation.md) and [eight feature checks](11-difficulty-scoring.md). Distinguish rejected candidates from missing infrastructure.
3. **Check capacity before spending.** Build the global cluster graph. Use [14's matching capacity](14-deterministic-selection.md) over structurally eligible candidates before empirical filtering. If even that upper bound cannot meet the quotas, stop the full build before paid calls. Return deficits. Pilot work can proceed separately. Expand the reviewed obligations or sources and recompute coverage in a new run.
4. **Measure in fixed rounds.** Sort candidates within each category by descending feature hits, then content hash and candidate ID. Visit categories in the table order in round-robin fashion, skipping empty queues. Freeze the resulting list. Submit at most 25 new candidates per round, fewer only for the final round. Complete the round before starting another. Reuse receipts only under [13's rules](13-empirical-calibration.md). Budget exhaustion pauses the same list. A complete selection requires every scheduled candidate to have a terminal disposition. Do not stop mid-round based on early solve rates.
5. **Select and package.** After the entire planned calibration list closes, require a full [hard selection](14-deterministic-selection.md). Write every disposition and a capacity waterfall by category. Revalidate post-export checks, reconstruct each selected reference in a clean environment and run a private-artifact leak scan. Never substitute an easier task or silently lower the target.
6. **Promote and recover.** Stage the release under its decision ID. Atomically update a local current-version pointer after a second offline selection matches. Keep prior versions read-only. On a revoked source or verified defect, mark affected releases withdrawn, restore the last unaffected pointer and invalidate downstream caches. Resume from the first failed or changed dependency.

## Output boundary

| Relative path under the run | Audience and purpose |
| --- | --- |
| `locks/`, `profiles/`, `ledgers/` | Author-only frozen input manifests, reviews, split groups, clusters and progress |
| `public/<task_id>/` | Solver-visible ticket, schemas, model spec and starting project. Inject scoped development credentials at installation. |
| `private/<candidate_id>/` | Private task and population records, hidden sources, answer keys, `verification.json`, `mutation-report.json`, feature evidence and workload traces |
| `attempts/<campaign_id>/<candidate_id>/<slot>/<attempt_index>/` | Private attempt receipt, artifact, trace and diagnostics |
| `selection/` | Private decisions, reasons, quotas, shortfalls and sealed evidence references |
| `releases/<decision_id>/` | Verified public and private package roots, package manifest and install instructions with separate access rules |

Never mount the author workspace in a solver container. For downstream training, store public observation and action transcripts, final submitted artifact digest, candidate ID, model and harness versions, termination, token/cost metrics, valid-label flag and returned reward. Remove secrets, grader-only diagnostics, hidden inputs and reference material. Exclude invalid groups and all held-out records. Freeze the corpus before evaluating a training run. Report full-task solves separately from stage rewards, by category and mode, against the same pinned baseline.
