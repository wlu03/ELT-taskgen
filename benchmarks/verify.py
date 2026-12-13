"""Replay the draft pipeline, plan checks and reference workloads locally."""

from __future__ import annotations

import argparse
import json
import math
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results"
COMPARE = ROOT.parent / "ELT-Environment/benchmarks/compare.py"
RELEASES = ROOT / "runs/batch50_20260919/releases"
WORKSPACES = ROOT / "runs/new50_population_ablation_20261119/workspaces"


def run(*arguments, stdout=subprocess.PIPE):
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    env.setdefault("ELT_TASKGEN_DATA_ROOT", str(ROOT.parent / "ELT-training-data"))
    return subprocess.run(
        [sys.executable, *arguments], cwd=ROOT, env=env, check=True, text=True, stdout=stdout
    ).stdout


def draft(workspace):
    # This is the first subprocess in the verifier. RUSAGE_CHILDREN.ru_maxrss
    # is a high-water mark across children and cannot be subtracted.
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter()
    run(
        "-m",
        "elt_taskgen.cli",
        "pipeline",
        "--workspace",
        workspace,
        "--bench-root",
        ROOT.parent / "ELT-Bench",
        "--candidate-count",
        "50",
        "--readiness-profile",
        "draft",
        "--seed",
        "0",
    )
    elapsed = time.perf_counter() - start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    run(HERE / "drafts.py", workspace, "--reference", RESULTS / "draft.json")
    return {
        "wall_s": elapsed,
        "cpu_s": after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
        "peak_rss_bytes": after.ru_maxrss * (1 if sys.platform == "darwin" else 1024),
    }


def ratio(raw):
    value = float(raw)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("expected a finite positive ratio")
    return value


def check(name, current, limits):
    saved = json.loads((RESULTS / f"{name}.json").read_bytes())
    print(
        f"{name:12s} {current['wall_s']:7.2f} s wall   {current['cpu_s']:7.2f} s CPU"
        f"   {current['peak_rss_bytes'] / 1e6:5.0f} MB peak",
        flush=True,
    )
    for field, bound in limits.items():
        if bound is None:
            continue
        baseline = saved["after"][field] if name == "plans" else saved["metrics"][field]["after"]
        if not 0 <= current[field] <= baseline * bound:
            raise SystemExit(f"{name} {field} outside the allowed {bound:g}× of {baseline:g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rewards", action="store_true", help="Include the two local reward corpora"
    )
    parser.add_argument("--max-time-ratio", type=ratio, help="Cap wall and CPU time vs saved runs")
    parser.add_argument("--max-memory-ratio", type=ratio, help="Cap peak RSS vs saved runs")
    args = parser.parse_args()
    if not COMPARE.is_file():
        parser.error(f"missing sibling comparator {COMPARE}")
    if args.rewards and not (RELEASES.is_dir() and WORKSPACES.is_dir()):
        parser.error(f"--rewards needs both {RELEASES} and {WORKSPACES}")
    limits = {
        "wall_s": args.max_time_ratio,
        "cpu_s": args.max_time_ratio,
        "peak_rss_bytes": args.max_memory_ratio,
    }
    with tempfile.TemporaryDirectory(prefix="elt-draft-") as tmp:
        work = Path(tmp) / "draft"
        check("draft", draft(work), limits)
        plans = run(HERE / "plans.py", "--workspace", work, "--reference", RESULTS / "plans.json")
        check("plans", json.loads(plans), limits)

        def verify(name, cases, *command):
            path = Path(tmp) / "replay.jsonl"
            with path.open("w") as stream:
                run(*command, stdout=stream)
            report = run(
                COMPARE, "--reference", RESULTS / f"{name}.json", path, "--cases", str(cases)
            )
            metrics = {k: row["after"] for k, row in json.loads(report)["metrics"].items()}
            bounds = dict(limits)
            if name != "rewards":
                bounds["staged_bytes"] = 1
            check(name, metrics, bounds)

        generate = (HERE / "populations.py", "--workspace", work, "--all")
        verify("reference", 250, *generate, "--reference")
        verify("populations", 250, *generate)
        if args.rewards:
            verify(
                "rewards",
                3260,
                HERE / "rewards.py",
                "--releases",
                RELEASES,
                "--workspaces",
                WORKSPACES,
            )


if __name__ == "__main__":
    main()
