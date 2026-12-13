"""Replay generated fixtures and all reference marts in an isolated in-memory DB.

Select the same workspace and Python executable for each run. Set PYTHONPATH
to the checkout's src/ to change the implementation under test. No external
backends, agents, or credentials are used.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import resource
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from elt_taskgen.generation import source_data
from elt_taskgen.models import PopulationName, TaskIR, canonical_json
from elt_taskgen.reference import runner, solution
from elt_taskgen.reference.duckdb_sandbox import sandboxed_memory_connection
from elt_taskgen.sql_identifiers import quote_sql_identifier


@contextmanager
def measure(metrics, operation):
    cpu = time.process_time()
    wall = time.perf_counter()
    yield
    for name, elapsed in (
        ("wall_s", time.perf_counter() - wall),
        ("cpu_s", time.process_time() - cpu),
    ):
        key = operation + "_" + name
        metrics[key] = metrics.get(key, 0) + elapsed


def fixture_digest(root):
    digest = hashlib.sha256()
    total = 0
    for path in sorted(root.rglob("*")):
        if path.is_file():
            with path.open("rb") as f:
                file_hash = hashlib.file_digest(f, "sha256").hexdigest()
            total += path.stat().st_size
            digest.update(canonical_json([path.relative_to(root).as_posix(), file_hash]).encode())
    return digest.hexdigest(), total


def run(task, population, out_dir):
    metrics = {}
    with measure(metrics, "generate"):
        rows = source_data.generate_rows(task, population)
    expected = {name: len(batch) for name, batch in rows.items()}
    with measure(metrics, "render"):
        source_data.render_population(task, population, rows, out_dir)
    del rows

    inputs = hashlib.sha256()
    results = hashlib.sha256()
    result_rows = 0
    with sandboxed_memory_connection(threads=1) as con:
        with measure(metrics, "load"):
            counts = solution.load_sources_duckdb(task, out_dir, con).counts
        if counts != expected:
            raise ValueError(f"{task.task_id} population {population.value} row counts differ")
        for mart in task.marts:
            with measure(metrics, "query"):
                output = solution.execute_mart(con, mart, task.reference.sql_by_mart[mart.name])
            result_rows += len(output)
            results.update(canonical_json([mart.name, output]).encode())
            del output
        for table in task.tables:
            inputs.update(canonical_json([table.name, counts[table.name]]).encode())
            ident = quote_sql_identifier(table.name, force=True)
            cursor = con.execute(f"SELECT * FROM {ident}")
            while batch := cursor.fetchmany(4096):
                inputs.update(
                    json.dumps(
                        batch, default=str, ensure_ascii=False, separators=(",", ":")
                    ).encode()
                )
    fixtures, size = fixture_digest(out_dir)
    return {
        "task": task.task_id,
        "population": population.value,
        "tables": len(task.tables),
        "marts": len(task.marts),
        "rows": sum(counts.values()),
        "output_rows": result_rows,
        "fixtures_sha256": fixtures,
        "inputs_sha256": inputs.hexdigest(),
        "outputs_sha256": results.hexdigest(),
        "staged_bytes": size,
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        * (1 if sys.platform == "darwin" else 1024),
        **metrics,
    }


def reference_run(task, population, workspace):
    """Exercise the real frozen-row check and separate strict gold computation."""
    out_dir = runner.population_dir(workspace, task.task_id, population)
    metrics = {}
    with measure(metrics, "materialize"):
        source_data.materialize_population(task, population, out_dir)
    with measure(metrics, "verify"):
        manifest = source_data.verify_population_manifest(task, population, out_dir)
    with measure(metrics, "reference"):
        output = runner.run_reference(task, population, workspace)
        digests = runner.run_digests(task, output)
    return {
        "task": task.task_id,
        "population": population.value,
        "tables": len(task.tables),
        "marts": len(task.marts),
        "rows": sum(output.stage1_counts.values()),
        "output_rows": sum(map(len, output.mart_rows.values())),
        "fixtures_sha256": hashlib.sha256(canonical_json(manifest["files"]).encode()).hexdigest(),
        "inputs_sha256": hashlib.sha256(
            canonical_json(manifest["logical_rows"]).encode()
        ).hexdigest(),
        "outputs_sha256": digests.joint,
        "staged_bytes": sum((out_dir / path).stat().st_size for path in manifest["files"]),
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        * (1 if sys.platform == "darwin" else 1024),
        **metrics,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    select = parser.add_mutually_exclusive_group(required=True)
    select.add_argument("--all", action="store_true")
    select.add_argument("--task", action="append", help="task directory glob, repeatable")
    parser.add_argument("--population", action="append", choices=[p.value for p in PopulationName])
    parser.add_argument(
        "--reference",
        action="store_true",
        help="Time full materialization, manifest verification and strict reference",
    )
    args = parser.parse_args()
    paths = sorted((args.workspace / "tasks").glob("*/task_ir.json"))
    if not paths:
        parser.error("the workspace contains no task IRs")
    for glob in args.task or ():
        if not any(fnmatch.fnmatchcase(path.parent.name, glob) for path in paths):
            parser.error(f"task pattern matched nothing: {glob!r}")
    for path in paths:
        if not args.all and not any(fnmatch.fnmatchcase(path.parent.name, g) for g in args.task):
            continue
        task = TaskIR.model_validate_json(path.read_bytes())
        for population in PopulationName:
            if args.population and population.value not in args.population:
                continue
            with tempfile.TemporaryDirectory(prefix="elt-population-") as out:
                replay = reference_run if args.reference else run
                record = replay(task, population, Path(out))
            print(json.dumps(record, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
