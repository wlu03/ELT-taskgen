"""Offline checks for the example. No download or task registration."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from elt_taskgen.models import BackendAssignment, PopulationSpec, TableSpec
from examples.huggingface import load_openalex as loader


def shard(rows: list[dict]) -> bytes:
    return gzip.compress("\n".join(map(json.dumps, rows)).encode(), mtime=0)


class OpenAlexExampleTest(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"id": f"https://openalex.org/W{i}", "publication_year": 2003 if i <= 90 else 2016,
             "cited_by_count": 4 if i <= 90 else 0}
            for i in range(1, 141)
        ]
        self.rows.append({"id": "W141", "publication_year": 2016, "cited_by_count": 1})

    def test_projection_is_stable_under_reordering(self):
        data = shard(self.rows)
        other = shard(self.rows[::-1])
        rows = loader.load_rows(data, loader.sha(data))
        self.assertEqual(rows, loader.load_rows(other, loader.sha(other)))
        self.assertEqual({r["work_id"] for r in rows}, {f"W{i}" for i in range(1, 141)})

    def test_duplicate_work_is_rejected(self):
        data = shard(self.rows + self.rows[:1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            loader.load_rows(data, loader.sha(data))

    def test_bad_citation_type_is_rejected(self):
        self.rows[0]["cited_by_count"] = True
        data = shard(self.rows)
        with self.assertRaisesRegex(ValueError, "citation"):
            loader.load_rows(data, loader.sha(data))

    def test_invalid_input_leaves_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "wrong.gz", Path(tmp) / "out"
            source.write_bytes(b"corrupted")
            with self.assertRaisesRegex(ValueError, "pinned bytes"):
                loader.build(source, out)
            self.assertFalse(out.exists())

    def test_offline_bundle_and_overwrite_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = shard(self.rows)
            src, out, catalog = root / "sample.gz", root / "out", root / "sources.json"
            src.write_bytes(data)
            inventory = json.loads(loader.CATALOG.read_bytes())
            self.assertIn(loader.SHARD, inventory["OA"]["example_paths"])
            inventory["OA"]["example_sha256"][loader.SHARD] = loader.sha(data)
            catalog.write_text(json.dumps(inventory), encoding="utf-8")
            with patch.object(loader, "CATALOG", catalog), patch.object(loader, "urlopen",
                    side_effect=AssertionError("unexpected download")):
                loader.build(src, out)
                with self.assertRaises(FileExistsError):
                    loader.build(src, out)
            meta = json.loads((out / "source.json").read_bytes())
            self.assertFalse(meta["training_approved"])
            self.assertEqual(meta["sha256"], loader.sha(data))
            self.assertEqual(set(meta["artifacts"]),
                             {"works.csv", "table.json", "backend.json", "development.json"})
            for name, digest in meta["artifacts"].items():
                self.assertEqual(digest, loader.sha((out / name).read_bytes()))
            table = TableSpec.model_validate_json((out / "table.json").read_bytes())
            backend = BackendAssignment.model_validate_json((out / "backend.json").read_bytes())
            pop = PopulationSpec.model_validate_json((out / "development.json").read_bytes())
            self.assertEqual(table.name, backend.table)
            self.assertEqual(len(pop.literal_rows[table.name]), 140)
            self.assertEqual(pop.name.value, "development")


if __name__ == "__main__":
    unittest.main()
