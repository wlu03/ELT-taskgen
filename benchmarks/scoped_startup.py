"""Audit the public Snowflake SWE workspace without Docker, secrets or inference."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import yaml

REPO = Path(__file__).resolve().parents[1]
HARNESS = REPO / "tools/elt_bench"
BENCH = REPO.parent / "ELT-Bench"

# The live coordinator and worker use separate interpreters. Both checkouts
# have their own top-level "common" module. Load each in the proper context.
with patch.object(sys, "path", [str(HARNESS), *sys.path]), patch.dict(sys.modules):
    from attempt import install_attempt_inputs
    from swe_worker import configure_scoped_templates, load_runner

UPSTREAM = load_runner(BENCH / "agents/SWE-agent/run_elt.py")


def field_file_bytes(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted((root / "documentation").glob("*.md"))
        if p.name != "README.md"
    }


def solver_text(source: str) -> tuple[str, int]:
    """Independently compare all task text, except known installation details."""
    introduction, marker, requirements = source.partition("\n# ")
    if "docs/RUNTIME_STATUS.md" not in introduction or not marker:
        raise ValueError("Inspect the public index before changing the scoped reference")
    contract, section, tables = requirements.partition("## Source tables\n")
    if not section or "## Transformation specification" not in contract:
        raise ValueError("Missing public task specification")
    contract, replacements = re.subn(
        r"Create every mart in the same database and schema the raw source\n"
        r"tables are loaded into: the destination namespace named in\n"
        r"`config.yaml`\. A mart built in any other schema is not found and does\n"
        r"not count, so do not route marts to a separate schema\.",
        "Create the requested models in the destination namespace assigned in `config.yaml`.",
        contract,
    )
    if replacements != 1:
        raise ValueError("Review changes to the warehouse instructions")
    tables, counts = re.subn(
        r"^(Source table \w+ of the \w+ database) \(\d+ real rows\)\.$", r"\1.", tables, flags=re.M
    )
    return "# " + contract + section + tables, counts


def audit(source: Path) -> dict:
    result = Counter()
    signatures = set()
    hashes = set()
    digest = sha256()
    with TemporaryDirectory(prefix="scoped-swe-audit-") as directory:
        root = Path(directory)
        profile = root / "agent.yaml"
        UPSTREAM.write_destination_config("snowflake", profile)
        templates = yaml.safe_load(profile.read_bytes())["agent"]["templates"]
        configure_scoped_templates(templates)
        prompt = templates["system_template"] + "\n" + templates["instance_template"]
        if re.search(
            "check_job_status|reference plan|reward|grader|answer.key|score", prompt, re.I
        ):
            raise ValueError("Unexpected instruction in scoped SWE template")
        for index, public in enumerate(sorted(p for p in source.iterdir() if p.is_dir())):
            installed = root / str(index) / "inputs"
            solver = installed.parent / "workspace"
            config = yaml.safe_load((public / "config.yaml").read_bytes())
            install_attempt_inputs(
                public,
                installed,
                config,
                b"offline-key-material",
                SimpleNamespace(username="offline", password="offline-password"),
                "00000000-0000-0000-0000-000000000001",
                1234,
                {"account": "fixture", "user": "solver", "role": "temp", "warehouse": "test"},
                "offline.invalid",
            )
            notes = (installed / "documentation/README.md").read_bytes()
            UPSTREAM.copy_task_input(installed, solver)
            if (solver / "documentation/README.md").read_bytes() != notes:
                raise ValueError("The client changed the installed task instructions")
            if any(solver.rglob("*_credential.json")) or (solver / "check_job_status.py").exists():
                raise ValueError("Unexpected host credential or legacy checker")
            if yaml.safe_load((solver / "config.yaml").read_bytes()) != config:
                raise ValueError("Corrupted connector or warehouse settings")
            static = field_file_bytes(solver)
            if (solver / "sync_jobs.py").read_bytes() != (HARNESS / "sync_jobs.py").read_bytes():
                raise ValueError("Wrong sync helper")
            sync = static["documentation/trigger_job.md"].decode()
            if not all(f"sync_jobs.py {cmd}" in sync for cmd in ("trigger", "status")):
                raise ValueError("Missing scoped sync instructions")
            names = [
                "data_model.yaml",
                "elt/main.tf",
                *("schemas/" + file.name for file in sorted((public / "schemas").glob("*.csv"))),
            ]
            for name in names:
                if (solver / name).read_bytes() != (public / name).read_bytes():
                    raise ValueError(f"Modified public {name}")
            name = "documentation/README.md"
            expected, removed = solver_text((public / name).read_text())
            staged = (solver / name).read_text()
            if not staged.endswith(expected):
                raise ValueError("Business requirements changed")
            header = staged.removesuffix(expected)
            if re.search(
                r"RUNTIME_STATUS|does not count|real rows|reward|grader|oracle", header, re.I
            ):
                raise ValueError("Unexpected installer text")
            guide = sha256((prompt + header).encode())
            for relative, data in static.items():
                guide.update(relative.encode())
                guide.update(sha256(data).digest())
            guide.update(sha256((solver / "sync_jobs.py").read_bytes()).digest())
            signatures.add(guide.hexdigest())
            hashes.add(sha256(staged.encode()).digest())
            for relative in [name, *names]:
                digest.update(relative.encode())
                digest.update(sha256((solver / relative).read_bytes()).digest())
            result.update(
                tasks=1,
                streams=len(names) - 2,
                models=len(yaml.safe_load((solver / "data_model.yaml").read_bytes())["models"]),
                legacy_namespace_replacements=1,
                catalog_counts_removed=removed,
            )
    if len(signatures) != 1 or len(hashes) != result["tasks"]:
        raise ValueError("Inconsistent shared guide or duplicate task specifications")
    return {**result, "shared_sha256": signatures.pop(), "tasks_sha256": digest.hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    report = audit(args.inputs)
    if args.reference and json.loads(args.reference.read_bytes()) != report:
        raise SystemExit("Scoped solver inputs differ from the reviewed roster")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
