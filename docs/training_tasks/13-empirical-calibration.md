# 13 · Measure how often agents solve the whole task

[Roadmap](18-implementation-roadmap.md) · [Difficulty features](11-difficulty-scoring.md) · [Selection](14-deterministic-selection.md) · [Verification](16-verifier-architecture.md)

**Decision for the pilot.** Run 20 valid attempts per qualified training candidate. Count an attempt as a solve only if every declared stage passes. Freeze those observations, then select from the frozen data. This measures difficulty for one specified set of agents, tools and limits. The same SQL problem can be substantially easier under a different harness.

## What changes

The current [calibrator](../../src/elt_taskgen/corpus/calibration.py) presents load and SQL submissions separately. The existing [empirical rate](../../src/elt_taskgen/corpus/selection.py#L166-L178) averages per-model variant rates. Keep that evidence in its original format. Add a separate whole-task campaign and record its results alongside the existing measurements. Reuse the roster reader, validation and cache design. Do not manufacture separate EL and T results from whole-project attempts.

A candidate must already pass source, split, contamination, oracle, mutation, isolation and [structural](11-difficulty-scoring.md) checks. Only the training partition enters this campaign. Reserve validation for a separate evaluation after the selection policy is fixed. Never select tasks using the held-out benchmark.

## Freeze the experiment

1. **Resolve a roster once.** For v1 take the three mandatory entries from [agents.yaml](../../config/agents.yaml#L99-L127) in file order, with 8, 8 and 4 slots. Omit the optional fourth tier even if configured. Resolve exact provider model revisions, endpoint identity, tool support and generation settings. If a model is unavailable or unpinnable, hold the campaign or declare a new roster version and restart the affected comparison.
2. **Pin one harness.** Start with the [SWE runner](https://github.com/wlu03/ELT-Environment/blob/7b499e7b390cab83b896426f1b774e732f1d152c/src/elt_environment/runner.py#L35-L84) and local DuckDB. Run a harmless smoke job for each tier before spending on calibration. The proposal uses a 100-turn limit, 65,536-token context, 8,192-token response limit and 7,200-second wall limit per attempt. Verify that the installed runner actually enforces them. Freeze harness code, prompts, images, engine, resources, network settings, feedback policy and verifier versions. Never silently substitute a model or shorten a run.
3. **Seal the inputs.** Use [the identity rules](17-corpus-generation.md) to compute `campaign_id` from the common protocol and `content_hash` from each candidate's complete frozen bundle. Bind both to every trial. Snapshot the selected population fixtures, reference results, initializer, grading thresholds and task-specific runner settings. Store credential references outside the experiment digest.
4. **Plan the spend.** Require a live budget and cost ceiling supplied by the operator for any paid run. The [example plan](training-plan.example.yaml) is offline by default. Reserve the next attempt's maximum cost atomically before scheduling it. On budget exhaustion checkpoint the remaining slots as pending. Never pick candidates simply because their calls finished first.

### Trial protocol

| Slot numbers | Solver tier | Valid attempts |
| --- | --- | ---: |
| 0–7 | First required roster entry | 8 |
| 8–15 | Second required entry | 8 |
| 16–19 | Third required entry | 4 |

Use a fresh workspace and reset the external state for every slot. Derive the slot seed from `H("slot", campaign_id, candidate_id, content_hash, slot)`. Record whether the provider accepts seeds. The solver sees only the public ticket, development inputs and editable project. Collect one submission and grade that same submission across all required hidden suites. A timed task's seven paired measurements belong to one attempt. Never treat different hidden datasets or timing repetitions as independent solves.

## Count attempts consistently

| Observed outcome | Slot accounting |
| --- | --- |
| Valid submission, some stages failed | Count one valid attempt and zero solves. Keep the binary stage results for diagnosis. |
| Agent submits invalid code, omits a required artifact or exhausts enforced agent limits on a healthy runner | Count one valid failure. Apply the declared stage checks wherever evidence remains. Do not retry a bad solution. |
| Provider outage, broken fixture, missing reference, crashed harness or unreliable benchmark control | Mark invalid. Preserve the reason. Retry only that slot with the same inputs and solver settings. |
| Attribution unclear or two contradictory valid receipts | Quarantine the candidate pending review. Do not choose the more favorable result. |

Use attempt indices 0, 1 and 2 for the original run and at most two infrastructure retries. Preserve the first valid result per slot, all invalid receipts and any billing records. If the submission exists and only grading failed, replay the identical submission first. Exhausted slots leave an incomplete campaign for that candidate. A run with 19 valid trials cannot be rescaled to 20.

## Aggregate once

Persist [verified attempts](16-verifier-architecture.md) under the private run directory. Validate the exact roster, distinct slots 0–19, content hashes, campaign, evidence digests, retry order and stage names. Reject inconsistent counts or Boolean values. Compute each solve from the verified stage map. Use integer counts for all decisions.

| Full solves out of 20 | Disposition |
| ---: | --- |
| 0 | Feasibility review. Check the reference, instructions, harness and failure traces. |
| 1–6 | Eligible for the hard pool if all other checks pass. |
| 7–13 | Medium. Keep outside the hard pool. |
| 14–19 | Easy. Keep outside the hard pool. |
| 20 | Trivial for this campaign. Keep for regression checks only. |

The proposed hard boundary is `0 < 3 × solves < 20`. Each attempt counts once, so the three tiers contribute in the fixed ratio 8:8:4. Report tier-specific success counts separately. A result of 6/20 and one of 7/20 are close estimates. Treat their classification as a reproducible pilot rule, without claiming a statistically significant difference. For a sensitivity check, publish how the selected counts would change at cutoffs of five and seven solves. Keep the official cutoff fixed throughout this run.

**Worked example.** The quality task passes both stages on four attempts, only detection on twelve and neither on four. The average training reward is `(4 + 12/2) / 20 = 0.50`. Its solve rate is `4/20 = 0.20`. The selector uses four solves. An agent that always gets one stage right and never solves the task triggers feasibility review even though its average reward is also 0.50.

## Evidence and replay

Store one `calibration-v1` summary per candidate. Include `candidate_id`, `content_hash`, `campaign_id`, sorted slot receipt hashes, tier counts, `valid_attempts`, `solves`, per-stage counts, invalid reasons, actual cost and the decision. Hash the canonical decision inputs separately from volatile timings and costs. Sign or seal the summary with the run's trusted evidence store. Cache reuse requires a byte-identical bundle, unchanged campaign and verified receipts. Changes to hidden tests or the starter invalidate previous measurements.

For 100 selected tasks the absolute lower bound is 2,000 valid attempts. Calibrating 1,000 candidates would take 20,000 valid attempts before retries. Reduce cost by checking structural eligibility and duplicates first, then calibrate fixed batches as described in [17](17-corpus-generation.md). Publish the eligible pool and the attempted subset. A ranking describes the candidates actually measured. Live model responses can vary even at a fixed seed. Replaying the selector over immutable evidence must reproduce the same IDs without model calls.

### Acceptance tests

- Shuffle receipts and verify identical counts and classification. Exercise the boundaries 0, 1, 6, 7, 13, 14, 19 and 20.
- Replace one valid slot with a duplicate, change a model revision, change a single hidden row or swap a grader digest. Each must prevent reuse.
- Interrupt after slot 8, resume and verify the same planned slot IDs with no duplicate charges for completed work.
- Confirm the held-out partition never enters calibration and a broken harness produces no negative training label.
- Validate promotion on a frozen, separately sampled evaluation set. Never tune thresholds on that set.
