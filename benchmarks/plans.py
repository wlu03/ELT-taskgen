"""Replay the plan contract on a draft, including every single-field mutation.

Keep the benchmark and test harness fixed. Use PYTHONPATH to select the
implementation. The output contains digests, never the SQL or diagnostics.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import resource
import sys
import time
from itertools import chain
from pathlib import Path

from elt_taskgen.generation.mart_plan import validate_plan
from elt_taskgen.models import TaskIR, canonical_json
from elt_taskgen.reference import solution


def replay(workspace):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tests.test_plan_contract import AgreementUnderMutation

    contract = AgreementUnderMutation()
    cases = sorted((workspace / "tasks").glob("*/task_ir.json"))
    if not cases:
        raise ValueError("no tasks in workspace")
    inputs, outputs = hashlib.sha256(), hashlib.sha256()
    plans = checks = accepted = compiled = 0
    start, cpu = time.perf_counter(), time.process_time()
    for path in cases:
        body = path.read_bytes()
        inputs.update(hashlib.sha256(body).digest())
        task = TaskIR.model_validate_json(body)
        for mart in task.marts:
            plans += 1
            for label, candidate in chain([("original", mart)], contract._mutants(mart)):
                marts = tuple(candidate if m.name == mart.name else m for m in task.marts)
                trial = task.model_copy(update={"marts": marts})
                problems = validate_plan(trial, candidate.plan)
                reasons = solution.plan_compilation_problems(trial, candidate)
                try:
                    sql = solution.compile_plan_sql(trial, candidate)
                except solution.PlanCompilationError:
                    sql = None
                if bool(reasons) != (sql is None) or (not problems and sql is None):
                    raise ValueError(
                        f"inconsistent verdicts for {task.task_id}/{mart.name}/{label}"
                    )
                result = [task.task_id, mart.name, label, problems, reasons, sql]
                outputs.update((canonical_json(result) + "\n").encode())
                checks += 1
                accepted += not problems
                compiled += sql is not None
    return dict(
        tasks=len(cases),
        plans=plans,
        checks=checks,
        accepted=accepted,
        compiled=compiled,
        inputs_sha256=inputs.hexdigest(),
        outputs_sha256=outputs.hexdigest(),
        wall_s=time.perf_counter() - start,
        cpu_s=time.process_time() - cpu,
        peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        * (1 if sys.platform == "darwin" else 1024),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--reference", type=Path, help="Require matching counts and digests")
    args = parser.parse_args()
    result = replay(args.workspace)
    if args.reference:
        expected = json.loads(args.reference.read_text())
        expected = expected.get("after", expected)
        for key, value in result.items():
            if key not in {"wall_s", "cpu_s", "peak_rss_bytes"} and value != expected[key]:
                parser.error(f"{key} differs from reference")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
