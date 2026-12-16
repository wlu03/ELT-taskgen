# 14 · Select hard tasks without filling gaps with easier ones

[Roadmap](18-implementation-roadmap.md) · [Difficulty](11-difficulty-scoring.md) · [Calibration](13-empirical-calibration.md) · [Split policy](15-deduplication-contamination.md) · [Run plan](17-corpus-generation.md)

**Decision.** Select the largest possible set of eligible, distinct hard tasks within the requested category limits. Among equally large sets, prefer the hardest candidates using a fixed order. Report every shortage. A 97-task result against a 100-task request is an incomplete build.

## Why a separate selector is needed

The existing [EL/T selector](../../src/elt_taskgen/corpus/selection.py#L372-L424) expects two accepted variants and keeps the first eligible ID per family and cluster. Its [quota logic](../../src/elt_taskgen/corpus/selection.py#L583-L610) can use other bands to fill a deficit. A local probe at `e0e959d` requested two hard tasks from three structural fixtures containing zero hard candidates. It returned an easy task and a medium task in both input orders. Preserve that behavior for existing callers. Add a separate proposed module at `src/elt_taskgen/corpus/training_selection.py` for the new training contract.

## 1. Validate the selection snapshot

Freeze one [configuration and input manifest](17-corpus-generation.md), [cluster ledger](15-deduplication-contamination.md) and campaign. Recompute each referenced digest. The selector performs no network, model calls or data generation.

| Gate in order | Evidence required | If it fails |
| --- | --- | --- |
| Identity | Unique candidate ID, immutable content, campaign and matching rule versions | Stop on conflicting receipts. Collapse identical repeated receipts. |
| Scope | One requested primary category, allowed source and matching mode | Record `scope_mismatch`. A static history task cannot fill live CDC. |
| Split | Approved training projection, all roots in train, no held-out overlap, clean pre/post checks | Exclude and record the source or split decision. |
| Feasibility | Working reference, independent oracle, alternative solution, all required wrong solutions detected, reliable runner | Exclude and retain the failing case. |
| Structure | All eight probes measured with at least six verified hits | Exclude if below threshold. Missing probes block measurement. |
| Empirical | Exact campaign and bundle, 20 valid slots, 1–6 full solves | Zero goes to review, seven or more are outside the band. Pending evidence cannot qualify. |
| Independence | No cluster already consumed by a previous release. One representative per cluster globally | Record the winning candidate or prior release. |

Every required approval must be current at release. If signed evidence has changed or a budget interruption left the cohort unfinished, retain a diagnostic preview and block publication. Never count the number of correct stages as a difficulty observation.

## 2. Rank and allocate

Order eligible candidates by **fewest full solves**, then **most verified features**, then ascending `content_hash` and `candidate_id`. Equal denominators make integer comparisons sufficient. Restrict each candidate to one category. Compute maximum cardinality using a bipartite matching of category slots to distinct clusters. Each edge means at least one qualifying candidate can fill that slot.

A greedy choice can waste a scarce slot. Suppose a cluster has a quality candidate with one solve and an analytics candidate with two solves. A second cluster has only a quality candidate with three solves. With one slot for each category, choosing the first quality candidate leaves analytics empty. Select the analytics candidate and the second quality candidate to meet both quotas.

To make the answer unique, visit the ranked candidates in order. Take the current candidate only if there is still a way to reach the maximum count with the remaining slots and clusters. This produces the lexicographically earliest feasible winner list of maximum size. Optimization priorities are count first, then this rank order. There is no additional hidden weight for a dataset. Report the final source and recipe mix.

### Executable example

Run this standalone Python 3.11+ example with synthetic records. It starts **after** digest, approval and trial verification. `verified` represents the combined checks, never an agent-provided field. The production reader must derive it from evidence. The example repeats a category's adjacency list across its individual slots, so no graph dependency is needed for the initial 100 slots.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Row:
    candidate_id: str
    category: str
    cluster_id: str
    solves: int
    feature_hits: int
    content_hash: str
    valid_attempts: int = 20
    verified: bool = True

def capacity(rows, limits, used):
    links = {k: set() for k in limits}
    for r in rows:
        if r.cluster_id not in used and limits[r.category]:
            links[r.category].add(r.cluster_id)
    edges = {k: sorted(v) for k, v in links.items()}
    owner = {}

    def place(category, seen):
        for cluster in edges[category]:
            if cluster in seen:
                continue
            seen.add(cluster)
            if cluster not in owner or place(owner[cluster], seen):
                owner[cluster] = category
                return True
        return False

    for category in sorted(limits):
        for _ in range(limits[category]):
            place(category, set())
    return len(owner)

def choose(rows, quotas):
    if not quotas or any(type(n) is not int or n < 0 for n in quotas.values()):
        raise ValueError("Invalid quotas")
    if len({r.candidate_id for r in rows}) != len(rows):
        raise ValueError("Resolve duplicate IDs before ranking")
    pool = sorted(
        (r for r in rows if r.verified and r.category in quotas
         and r.valid_attempts == 20 and 1 <= r.solves <= 6
         and 6 <= r.feature_hits <= 8),
        key=lambda r: (r.solves, -r.feature_hits, r.content_hash, r.candidate_id),
    )
    left, used, picked = dict(quotas), set(), []
    goal = capacity(pool, left, used)
    for i, r in enumerate(pool):
        if len(picked) == goal:
            break
        if not left[r.category] or r.cluster_id in used:
            continue
        after = left.copy()
        after[r.category] -= 1
        reserved = used | {r.cluster_id}
        if len(picked) + 1 + capacity(pool[i+1:], after, reserved) >= goal:
            picked.append(r.candidate_id)
            left, used = after, reserved
    assert len(picked) == goal
    return picked, left

rows = [
    Row("A", "quality", "shared", 1, 8, "a"),
    Row("B", "analytics", "shared", 2, 7, "b"),
    Row("C", "quality", "unique", 3, 6, "c"),
    Row("D", "quality", "easy", 18, 8, "d"),
    Row("E", "quality", "review", 0, 8, "e"),
    Row("F", "quality", "pending", 1, 8, "f", 19),
    Row("G", "quality", "weak", 1, 5, "g"),
    Row("H", "quality", "blocked", 1, 8, "h", verified=False),
]
q = {"quality": 1, "analytics": 1}
assert choose(rows, q) == (["B", "C"], {"quality": 0, "analytics": 0})
assert choose(rows[::-1], q) == choose(rows, q)
assert choose(rows, {"quality": 2, "analytics": 1})[1]["analytics"] == 1
assert choose(rows[3:], q) == ([], q)
print("Selection checks passed")
```

The third assertion exercises a real shortage. Two clusters can fill only two of three slots. The rank rule keeps A and C. If a future release needs minimum representation per family even under shortages, version that objective explicitly. A preview with an unmet quota cannot become the requested release.

## 3. Save and audit

Write a private `selection-v1` receipt with sorted input evidence hashes, policy digest, requested counts, feasible capacity, selected IDs in rank order, per-category shortfalls and a rejection or deferral reason for every other candidate. Distinguish `cluster_consumed`, `quota_full`, `reserved_for_capacity`, `unmeasured` and the failed gates above. Recheck the staged release against its contamination index under the coordinator lock. A fresh conflict requires a new receipt and reselection from the remaining eligible pool. Never edit the winner list by hand.

- Compare small pools with exhaustive enumeration, including an empty eligible pool, overlapping clusters and tied priorities. Check input-order, worker-count and hash-seed invariance.
- Assert zero hard candidates return zero selections. A category with unused capacity cannot borrow another category's tasks. A pending or changed campaign cannot fill a slot.
- Keep validation separate. Select validation examples by frozen family split and predefined coverage without looking at held-out solver results.
- Recompute on the same sealed evidence offline. Require byte-identical decision files, including the order of rejection rows. Store wall clocks, cost and runtime telemetry separately.
