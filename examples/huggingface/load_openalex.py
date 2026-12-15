"""Build the public example's development slice. No registration or model calls."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
from urllib.request import urlopen

from elt_taskgen.models import (
    Backend, BackendAssignment, ColumnSpec, ColumnType, PopulationName,
    PopulationSpec, TableSpec, derive_seed,
)

CATALOG = Path(__file__).with_name("sources.json")
SHARD = "data/works/updated_date=2025-07-30/part_0000.jsonl.gz"
MAX_BYTES = 6_000_000
COLUMNS = ("work_id", "publication_year", "cited_by_count")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_rows(data: bytes, expected_hash: str) -> list[dict]:
    if len(data) > MAX_BYTES or sha(data) != expected_hash:
        raise ValueError("OpenAlex input exceeds the bound or differs from the pinned bytes")
    result = {}
    with gzip.open(io.BytesIO(data), "rt", encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            year, citations = record["publication_year"], record["cited_by_count"]
            if year != 2003 and not (year == 2016 and citations == 0):
                continue
            work = record["id"].removeprefix("https://openalex.org/")
            if not re.fullmatch(r"W[0-9]+", work) or work in result:
                raise ValueError("invalid or duplicate work ID")
            if type(year) is not int or type(citations) is not int or not 0 <= citations < 2**31:
                raise ValueError("invalid year or citation count")
            result[work] = dict(work_id=work, publication_year=year, cited_by_count=citations)
    # Stable order unrelated to work ID, so a missing tie-breaker is observable.
    rows = sorted(result.values(), key=lambda row: sha(row["work_id"].encode("ascii")))
    counts = sorted((r["cited_by_count"] for r in rows if r["publication_year"] == 2003),
                    reverse=True)
    if len(rows) != 140 or len(counts) != 90 or counts[19:21] != [4, 4]:
        raise ValueError("development slice differs from the reviewed ranking fixture")
    return rows


def build(source: Path | None, output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"use an unused output path: {output}")
    source_catalog = CATALOG.read_bytes()
    entry = json.loads(source_catalog)["OA"]
    if entry["repo"] != "Mearman/OpenAlex" or not re.fullmatch("[0-9a-f]{40}", entry["revision"]):
        raise ValueError("wrong repository or unpinned revision")
    revision = entry["revision"]
    url = f"https://huggingface.co/datasets/Mearman/OpenAlex/resolve/{revision}/{SHARD}"
    with (source.open("rb") if source else urlopen(url, timeout=60)) as stream:
        data = stream.read(MAX_BYTES + 1)
    rows = load_rows(data, entry["example_sha256"][SHARD])
    table = TableSpec(
        name="works", primary_key=("work_id",),
        columns=(
            ColumnSpec(name="work_id", type=ColumnType.TEXT, description="OpenAlex ID as text."),
            ColumnSpec(name="publication_year", type=ColumnType.INTEGER,
                       description="Calendar year of publication."),
            ColumnSpec(name="cited_by_count", type=ColumnType.INTEGER,
                       description="Citations in the selected snapshot."),
        ),
    )
    backend = BackendAssignment(table="works", backend=Backend.POSTGRES)
    population = PopulationSpec(
        name=PopulationName.DEVELOPMENT, seed=derive_seed("oa_top_works", "development"),
        literal_rows={"works": tuple(rows)},
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        root = Path(staging) / "slice"
        root.mkdir()
        with (root / "works.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        for filename, model in (("table.json", table), ("backend.json", backend),
                                ("development.json", population)):
            (root / filename).write_text(model.model_dump_json(indent=2) + "\n", encoding="utf-8")
        manifest = {
            "dataset": entry["repo"], "revision": revision, "path": SHARD, "url": url,
            "sha256": sha(data), "bytes": len(data), "rows": len(rows),
            "license_tag": entry["license_tag"],
            "attribution": "OpenAlex works metadata, mirrored by Mearman.",
            "changes": "2003 works and 2016 zero-citation works in one shard. Strip ID prefix. "
                       "Project three columns and order by SHA-256 of the short ID.",
            "purpose": "public development example only", "training_approved": False,
            "loader_sha256": sha(Path(__file__).read_bytes()),
            "inventory_sha256": sha(source_catalog),
            "artifacts": {p.name: sha(p.read_bytes()) for p in sorted(root.iterdir())},
        }
        (root / "source.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        root.rename(output)
    print(f"{output}  {len(rows)} works  {manifest['artifacts']['works.csv']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--input", type=Path, help="local copy of the pinned compressed shard")
    choice.add_argument("--download", action="store_true", help="fetch the single pinned shard")
    parser.add_argument("--output", type=Path, required=True, help="new directory for this slice")
    args = parser.parse_args()
    build(args.input, args.output)


if __name__ == "__main__":
    main()
