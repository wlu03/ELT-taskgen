"""Verify a provider-free draft run and fingerprint its exact TaskIR files."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from elt_taskgen.models import task_from_json


def verify(workspace: Path, count: int, seed: int) -> dict:
    reports = list(workspace.glob("state/pipeline_runs/*/readiness.json"))
    if len(reports) != 1:
        raise ValueError(f"expected a fresh, single-run workspace, found {len(reports)} reports")
    report = json.loads(reports[0].read_bytes())
    config = report["config"]
    if (
        report["state"] != "COMPLETE"
        or report["profile"] != "draft"
        or config["profile"] != "draft"
        or config["seed"] != seed
        or config["candidate_count"] != count
        or report["blockers"]
        or report["costs"]["spent_usd"] != 0
    ):
        raise ValueError(
            "expected a completed provider-free draft run with the requested seed and count"
        )
    counts = report["counts"]
    for key in ("requested", "selected", "candidates_created", "in_progress"):
        if counts[key] != count:
            raise ValueError(f"expected {count} for {key}, got {counts[key]}")
    for key in ("blocked", "failed", "rejected", "stale", "accepted", "packaged", "exported"):
        if counts[key]:
            raise ValueError(f"unexpected {key} count {counts[key]}")
    records = {row["task_id"]: row for row in report["tasks"]}
    paths = {path.parent.name: path for path in (workspace / "tasks").glob("*/task_ir.json")}
    if len(records) != count or len(report["tasks"]) != count or paths.keys() != records.keys():
        raise ValueError("draft roster and registered tasks disagree")
    digest = hashlib.sha256()
    total_bytes = 0
    for name in sorted(paths):
        row = records[name]
        stages = row["stages"]
        if (
            not stages
            or stages[0]["stage"] != "intake"
            or stages[0]["state"] != "PASS"
            or any(stage["state"] != "NOT_RUN" for stage in stages[1:])
            or row["release_ready"]
            or row["runtime_certified"]
        ):
            raise ValueError(f"expected only intake to pass for {name}")
        payload = paths[name].read_bytes()
        task = task_from_json(payload.decode())
        if task.task_id != name or task.content_hash() != row["task_content_hash"]:
            raise ValueError(f"TaskIR does not match report for {name}")
        total_bytes += len(payload)
        digest.update(hashlib.sha256(name.encode()).digest())
        digest.update(hashlib.sha256(payload).digest())
    return {
        "benchmark": "draft",
        "tasks": count,
        "seed": seed,
        "task_ir_bytes": total_bytes,
        "verified_sha256": digest.hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("count must be positive")
    result = verify(args.workspace, args.count, args.seed)
    if args.reference:
        expected = json.loads(args.reference.read_bytes())
        if any(expected.get(key) != value for key, value in result.items()):
            parser.error("draft roster or TaskIR bytes changed")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
