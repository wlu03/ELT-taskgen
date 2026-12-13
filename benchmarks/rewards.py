"""Offline comparison replay on frozen release and/or workspace answer keys."""

from __future__ import annotations

import argparse
import hashlib
import json
import resource
import sys
import time
from itertools import groupby
from pathlib import Path

from elt_taskgen.models import TaskIR, canonical_json
from elt_taskgen.verification import typed_comparison, upstream_eval


def cases(root, kind):
    pattern = "*/private/*" if kind == "release" else "*/tasks/*"
    paths = sorted(root.glob(pattern + "/answer_key/gold/*/*.csv"))
    for parent, group in groupby(paths, key=lambda path: path.parents[3]):
        task_path = (parent / "semantic" if kind == "release" else parent) / "task_ir.json"
        task = TaskIR.model_validate_json(task_path.read_bytes())
        for path in group:
            yield f"{kind}/{path.relative_to(root).as_posix()}", path, task.mart(path.stem)


def order_digest(rows):
    """Verify every sorted row without making a second table-sized JSON buffer."""
    digest = hashlib.sha256(b"[")
    for start in range(0, len(rows), 512):
        if start:
            digest.update(b",")
        digest.update(canonical_json(rows[start : start + 512])[1:-1].encode())
    digest.update(b"]")
    return digest.hexdigest()


def measure(key, path, mart, scenario):
    start = time.monotonic()
    cpu = time.process_time()
    text = path.read_text(encoding="utf-8")
    columns, batch = upstream_eval.parse_canonical_csv(text)
    batch.reverse()
    if scenario == "mutated":
        if batch:
            batch[len(batch) // 2][columns[0]] = "change_for_replay"
        else:
            batch.append(dict.fromkeys(columns, "extra"))
    read_s = time.monotonic() - start
    results = {
        "typed": upstream_eval.compare_mart(text, batch, mart, actual_columns=columns),
        "upstream": upstream_eval.compare_mart_upstream(text, batch, mart, actual_columns=columns),
    }
    wall_s = time.monotonic() - start
    cpu_s = time.process_time() - cpu
    # Check the total order separately so joint changes to both sorted sides
    # cannot silently cancel out in a boolean grade.
    results["input"] = hashlib.sha256(text.encode()).hexdigest()
    results["typed_sort"] = order_digest(typed_comparison.sort_rows(batch, mart, columns))
    results["upstream_sort"] = order_digest(
        upstream_eval.sort_rows(batch, mart.key_columns, columns)
    )
    return {
        "table": key,
        "scenario": scenario,
        "rows": len(batch),
        "result": results,
        "wall_s": wall_s,
        "cpu_s": cpu_s,
        "read_s": read_s,
        "compare_s": wall_s - read_s,
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        * (1 if sys.platform == "darwin" else 1024),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--releases", type=Path)
    parser.add_argument("--workspaces", type=Path)
    args = parser.parse_args()
    if not args.releases and not args.workspaces:
        parser.error("select at least one source of frozen gold CSVs")
    for root, kind in ((args.releases, "release"), (args.workspaces, "workspace")):
        if not root:
            continue
        count = 0
        for key, path, mart in cases(root, kind):
            for scenario in ("reversed", "mutated"):
                print(json.dumps(measure(key, path, mart, scenario), sort_keys=True), flush=True)
            count += 1
        if not count:
            parser.error(f"no answer keys found under {root}")


if __name__ == "__main__":
    main()
