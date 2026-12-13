# Offline task generation and reward checks

Use the taskgen virtual environment and the real local source archives from
the [setup instructions](../README.md). These checks use no model provider,
Docker service, warehouse or live council. Run from `ELT-taskgen/` with sibling
`ELT-Bench` and `ELT-Environment` checkouts. Keep task and answer-key logs private.

## Combined regression check

```bash
.venv/bin/python benchmarks/verify.py
```

This creates a fresh 50-task draft in a private temporary directory and
checks the intake, 13,692 plan decisions, 250 reference runs and a separate
250-case fixture replay. The command checks the saved workload and output
digests, limits staged bytes to the saved totals and removes its temporary
files on exit. It uses the sibling `ELT-training-data` by default. Set
`ELT_TASKGEN_DATA_ROOT` to point at a different copy of those archives.

Add `--rewards` to check the two [local reward corpora](#rewards-on-existing-artifacts).
On comparable hardware add `--max-time-ratio 2 --max-memory-ratio 1.5` to
cap wall time and CPU time at twice their recorded medians and peak RSS at
1.5 times the median. Each workload is checked separately.

For the generated solver stacks, see the sibling [source service
checks](https://github.com/wlu03/ELT-Environment/blob/perf/agent-startup-and-replay/benchmarks/README.md#source-services).
They cover both the standard stdin transport and the coordinator's
read-only mounts, including actual PostgreSQL dumps and S3 contents.

## Draft intake

```bash
set -eu
umask 077
run=$(mktemp -d)
py="$PWD/.venv/bin/python"
compare=../ELT-Environment/benchmarks/compare.py
export ELT_TASKGEN_DATA_ROOT="$PWD/../ELT-training-data"
"$py" -m elt_taskgen.cli pipeline --workspace "$run/draft" \
    --bench-root ../ELT-Bench --candidate-count 50 --readiness-profile draft --seed 0
"$py" benchmarks/drafts.py "$run/draft" --reference benchmarks/results/draft.json
```

The verification fails on missing, duplicate, unexpected or stale tasks. It
checks the intake decision, absence of later approvals, task content hashes,
byte-for-byte TaskIR digest, requested profile and zero provider spend. Repeat
the same command on the same workspace to check recovery, or use a new empty
one for a timing run. On macOS, prefix the pipeline command with `/usr/bin/time -l`
for wall time, CPU and peak RSS.

The original shipped pool had stale checksums for the source catalog and
three packaged dlt manifests. The timing baseline used their actual checked-in
bytes in a disposable copy and the existing default generator repin operation.
It registered 49 tasks. A foreign-key witness could try to create a new
identifier in a fixed parent table. Preserving the fixed parent lets the
updated run register all 50. Comparing with the same 49-task selection gave
49 identical TaskIRs. With all 50 present, the batch recipe matcher changed
one earlier task's final mart and left 48 byte-identical.

The [saved draft timing](results/draft.json) gives three fresh runs of each
version. The earlier run also omitted intake seals, so its readiness report
considered the registrations stale. The updated command checks the ledger,
stored task and provenance under the task lock before recording intake. Later
review, execution, selection and release still require independent evidence.
Use fresh workspaces for comparisons. Old generator and admission evidence
can become stale when implementation or fixture fingerprints change.

## Plan validation

```bash
PYTHONPATH="$PWD/src" "$py" benchmarks/plans.py --workspace "$run/draft" \
    --reference benchmarks/results/plans.json
```

The [plan replay](results/plans.json) uses 237 original marts and their
single-field mutations. Across 13,692 checks it hashes every validation
problem, compiler diagnostic and SQL string. It also fails if a valid plan
cannot compile or the diagnostic disagrees with the compiler. Use the same
benchmark and mutation generator on both versions. Set `PYTHONPATH` to
select the implementation. The saved times are medians of three processes
per version, including the cost of computing the output digest.

Small caches keep immutable names, projection metadata and structural
diagnostics for unchanged expressions. The compiler still validates each
edited operation. The DuckDB check reuses successful bindings and short
binder diagnostics for the exact SQL and table definitions, including
types and nullability. Each new bind creates its own empty sandbox.
Initialization failures, interruptions, memory errors and large inputs
are retried. No query result or open connection is cached.

## Fixtures and reference results

```bash
PYTHONPATH="$PWD/src" "$py" benchmarks/populations.py \
    --workspace "$run/draft" --all --reference > "$run/reference.jsonl"
"$py" "$compare" --reference benchmarks/results/reference.json \
    "$run/reference.jsonl" --cases 250
PYTHONPATH="$PWD/src" "$py" benchmarks/populations.py \
    --workspace "$run/draft" --all > "$run/populations.jsonl"
"$py" "$compare" --reference benchmarks/results/populations.json \
    "$run/populations.jsonl" --cases 250
```

The full reference path materializes each population in a private temporary
directory, verifies its manifest, executes the reference runner and compares
the resulting evidence. The compatibility path times generation, rendering,
loading and query execution separately. The checks include 4,620 table loads,
5,200,211 input rows, 1,185 mart queries and 781,077 output rows. Use
`--task 'dlt__*'` in place of `--all` for a smaller run.

Generation retains parent keys through their last child. New population
directories are staged privately before publication. Existing populations
keep their in-place update behavior. The loader uses bounded batches for
canonical generated inputs. SQL outside the generator's restricted insert
syntax takes the full parser path. The tests exercise quoting, extra SQL,
invalid row widths, special values, decimal precision, and mixed backends.

The frozen-row check first compares whole rows in their original order,
including SQL NULLs. Any difference falls back to the duplicate-aware
multiset check and its original diagnostic. The strict PostgreSQL reader
keeps the exact textual staging result in DuckDB and sends bounded batches
through decimal validation. The [reference replay](results/reference.json)
fell from 578 to 126 seconds. Peak RSS across the three optimized runs
ranged from 494 to 771 MB, with a median of 499 MB. An additional set of
81 reference, batch and diagnostic tests passed on DuckDB 1.2.2, 1.4.5
and 1.5.5.

The measurements use the same 50 frozen inputs with each implementation.
To compare another checkout on that roster, set `PYTHONPATH=/path/to/ELT-taskgen/src`
and run this checkout's benchmark with the same interpreter and workspace.
Use `"$py" "$compare" before.jsonl after.jsonl --cases 250` to require exact
file, logical input and output hashes. For three repetitions, add
`--pair before2.jsonl after2.jsonl --pair before3.jsonl after3.jsonl`.

## Rewards on existing artifacts

```bash
PYTHONPATH="$PWD/src" "$py" benchmarks/rewards.py \
    --releases runs/batch50_20260919/releases \
    --workspaces runs/new50_population_ablation_20261119/workspaces \
    > "$run/rewards.jsonl"
"$py" "$compare" --reference benchmarks/results/rewards.json \
    "$run/rewards.jsonl" --cases 3260
```

These local, untracked corpora contribute 1,630 frozen gold tables. Each is
reversed, then separately mutated and scored by the typed and upstream
comparators. Additional untimed checks digest the input CSVs and both total
row orders. Either directory can be supplied alone. When using different data
make a new paired baseline. Saved references enforce the exact roster and
outputs. `--max-ratio wall_s=1.5` additionally rejects a run over 1.5 times the
saved optimized timing on a comparable machine.

For fast tests without the archived workloads, run the focused suite.

```bash
.venv/bin/python -m unittest tests.test_source_batches \
    tests.test_comparison_parity tests.test_runtime_source_paging \
    tests.test_runtime_source_environment tests.test_witness_minting
```
