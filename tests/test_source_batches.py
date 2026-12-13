"""Byte and scalar parity for the production source fast paths."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import duckdb
from elt_taskgen.demo_fixture import demo_task
from elt_taskgen.generation import source_data as sd
from elt_taskgen.models import ColumnSpec, PopulationName, TableSpec, canonical_json
from elt_taskgen.models import ColumnType as T
from elt_taskgen.reference import runner
from elt_taskgen.reference import solution as ref
from elt_taskgen.reference.duckdb_sandbox import sandboxed_memory_connection
from elt_taskgen.verification import strict_diagnostic as strict


def table(*columns):
    return TableSpec(
        name="events", columns=tuple(ColumnSpec(name=k, type=v, nullable=True) for k, v in columns)
    )


class TypedBatchTests(unittest.TestCase):
    def test_strict_batches_keep_all_38_digits_and_fail_on_rounding(self):
        spec = table(("value", T.DECIMAL), ("nested", T.JSON))
        limit = "9" * 29 + "." + "9" * 9
        values = [limit, "-" + limit, "1e-9", "9007199254740993.1", None] * 4
        with sandboxed_memory_connection(threads=1) as con:
            strict.create_strict_table(con, spec)
            rows = ({"value": x, "nested": {"x": 3}} for x in values)
            self.assertEqual(strict._strict_insert_rows(con, spec, rows), len(values))
            actual = con.execute("SELECT value, nested->>'x' FROM events").fetchall()
            self.assertEqual(actual, [(Decimal(x) if x else None, "3") for x in values])
            con.execute("DELETE FROM events")
            for invalid in ("1e-10", "1e29", "NaN", "-Infinity", True, "oops"):
                with self.subTest(value=invalid), self.assertRaises(ValueError):
                    strict._strict_insert_rows(
                        con, spec, [{"value": 1}] * 12 + [{"value": invalid}]
                    )
                self.assertEqual(con.execute("SELECT count(*) FROM events").fetchone()[0], 0)

    def test_streaming_columns_have_the_same_values_as_scalar_inserts(self):
        spec = table(
            ("order", T.BIGINT),
            ('extra"name', T.TEXT),
            ("score", T.FLOAT),
            ("when", T.TIMESTAMP),
            ("valid", T.BOOLEAN),
            ("data", T.JSON),
            ("date", T.DATE),
            ("amount", T.DECIMAL),
            ("unused", T.INTEGER),
        )
        payload = [
            {
                "order": 2**53 + 1,
                'extra"name': "'\0'' (hello)\t\\ø🚞\n",
                "score": -0.0,
                "valid": "yes",
                "when": "2026-10-01 00:03:04.123456",
                "date": "1998-01-01",
                "amount": "0.9214950862885405",
                "data": {"z": 4, "a": [1, 2]},
            },
            {
                "order": -(2**63),
                'extra"name': "",
                "score": 5e-324,
                "valid": "0",
                "date": "",
                "amount": 10,
                "data": "null",
            },
            {
                "order": str(2**63 - 1),
                'extra"name': "NULL",
                "valid": None,
                "when": "",
                "data": "",
                "score": 1.7976931348623157e308,
            },
            {},
        ] * 9
        with sandboxed_memory_connection(threads=1) as con:
            ref.create_table(con, spec)
            for row in payload:
                ref._insert_rows(con, spec, [row])
            expected = con.execute("SELECT * FROM events").fetchall()
            con.execute("DELETE FROM events")
            with patch.object(ref, "_INSERT_BATCH_ROWS", 11):

                def once():
                    for index, row in enumerate(payload):
                        if index == 11:
                            self.assertEqual(
                                con.execute("SELECT count(*) FROM events").fetchone()[0], 11
                            )
                        yield row

                self.assertEqual(ref._insert_rows(con, spec, once()), len(payload))
            actual = con.execute("SELECT * FROM events").fetchall()
            self.assertEqual(actual, expected)
            self.assertEqual(math.copysign(1, actual[0][2]), -1)

    def test_ieee_specials_are_not_sql_null(self):
        spec = table(("score", T.FLOAT))
        values = [float("nan"), float("inf"), float("-inf"), None] * 3
        with sandboxed_memory_connection(threads=1) as con:
            ref.create_table(con, spec)
            ref._insert_rows(con, spec, ({"score": v} for v in values))
            got = [r[0] for r in con.execute("SELECT * FROM events").fetchall()]
        self.assertTrue(math.isnan(got[0]))
        self.assertEqual(got[1:4], values[1:4])

    def test_overflow_and_invalid_values_still_fail(self):
        spec = table(("number", T.BIGINT))
        with sandboxed_memory_connection(threads=1) as con:
            ref.create_table(con, spec)
            for value in (2**63, -(2**63) - 1, True, 3.125, "malformed"):
                with self.subTest(value=value), self.assertRaises((duckdb.Error, ValueError)):
                    ref._insert_rows(con, spec, [{"number": 1}] * 20 + [{"number": value}])
            self.assertEqual(con.execute("SELECT count(*) FROM events").fetchone()[0], 0)


class FrozenContentTests(unittest.TestCase):
    def test_order_is_optional_but_multiplicity_and_all_null_rows_matter(self):
        spec = table(("order", T.BIGINT), ('a"b', T.TEXT), ("v", T.FLOAT))
        task = demo_task().model_copy(update={"tables": (spec,)})
        pop = PopulationName.PRIMARY
        blank = {c.name: None for c in spec.columns}
        first = {"order": 7, 'a"b': "", "v": 3.5}
        other = {"order": 7, 'a"b': None, "v": 3.5}
        frozen = [first, blank, other, first, blank]
        with tempfile.TemporaryDirectory() as tmp, runner.open_reference_connection() as con:
            root = Path(tmp)
            folder = runner.population_dir(root, task.task_id, pop) / "rows"
            folder.mkdir(parents=True)
            (folder / "events.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in frozen), encoding="utf-8"
            )
            ref.create_table(con, spec)
            for loaded, difference in (
                (frozen, 0),
                (list(reversed(frozen)), 0),
                (frozen + [blank], 1),
                (frozen[:-1], 1),
                ([other, *frozen[1:]], 2),
                ([blank] * 5, 6),
            ):
                with self.subTest(loaded=loaded):
                    con.execute("DELETE FROM events")
                    ref._insert_rows(con, spec, loaded)
                    result = runner._frozen_content_divergences(con, task, pop, root)
                    self.assertEqual(result.get("events", (0, ""))[0], difference)
                    self.assertEqual(con.execute("SHOW TABLES").fetchall(), [("events",)])


class GeneratedPostgresTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = table(
            ("id", T.BIGINT), ("note", T.TEXT), ("fraction", T.DECIMAL), ("ok", T.BOOLEAN)
        )

    def test_generated_literal_batches_equal_postgres_translation(self):
        notes = ["x'); SELECT 1; --", "it's ''quoted''", "🚲", None, ""]
        rows = [
            {
                "id": 2**53 + i,
                "note": notes[i % len(notes)],
                "fraction": (0.9214950862885405, -1e-8, -0.0, None)[i % 4],
                "ok": i % 2 == 0,
            }
            for i in range(501)
        ]
        path = sd.render_postgres(self.spec, rows, self.root)
        with sandboxed_memory_connection(threads=1) as con:
            ref.create_table(con, self.spec)
            with patch.object(ref, "parse", side_effect=AssertionError("unexpected full parse")):
                self.assertEqual(ref._load_postgres_sql(con, self.spec, path), 2)
            fast = con.execute("SELECT * FROM events").fetchall()
            con.execute("DELETE FROM events")
            with patch.object(ref, "_rendered_inserts", return_value=None):
                self.assertEqual(ref._load_postgres_sql(con, self.spec, path), 2)
            self.assertEqual(con.execute("SELECT * FROM events").fetchall(), fast)
            self.assertEqual(len(fast), len(rows))

    def test_strict_staging_retains_text_while_the_name_is_reused(self):
        rows = [
            {"id": i, "note": "row ' " + str(i), "fraction": i / 100, "ok": i % 2 == 0}
            for i in range(93)
        ]
        path = sd.render_postgres(self.spec, rows, self.root)
        with (
            sandboxed_memory_connection(threads=1) as con,
            patch.object(ref, "_INSERT_BATCH_ROWS", 11),
        ):
            expected = strict._staged_postgres_rows(con, self.spec, path)
            staged = strict._staged_postgres_rows(con, self.spec, path, stream=True)
            self.assertIs(iter(staged), staged)
            strict.create_strict_table(con, self.spec)
            self.assertEqual(strict._strict_insert_rows(con, self.spec, staged), len(rows))
            loaded = con.execute("SELECT * FROM events ORDER BY id").fetchall()
            self.assertEqual(
                loaded,
                [
                    (int(row["id"]), row["note"], Decimal(row["fraction"]), row["ok"] == "true")
                    for row in expected
                ],
            )

    def test_only_exact_complete_generated_sql_uses_the_shortcut(self):
        preamble, prefix = sd.postgres_load_header(self.spec)
        row = "(1, 'note', 0.1, TRUE);\n"
        valid = preamble + prefix + row
        self.assertEqual(ref._rendered_inserts(self.spec, preamble), [])
        self.assertEqual(len(ref._rendered_inserts(self.spec, valid)), 1)
        for changed in (
            valid + "SELECT 1;\n",
            valid + prefix + "(1, 'note', random(), FALSE);\n",
            valid.replace("0.1", "0.1::FLOAT"),
            valid.replace("0.1", "0.1, 0.2"),
            valid.replace("0.1", "/* expression */ 0.1"),
            valid.replace("note'", "a\\b'"),
            valid.replace("note'", "a\nb'"),
            valid.replace("note'", "a\0b'"),
            valid.replace("note'", "x'); SELECT 1; --'"),
            valid.replace('INTO "events"', 'INTO "other"'),
            valid[:-2],
        ):
            with self.subTest(suffix=changed[-60:]):
                self.assertIsNone(ref._rendered_inserts(self.spec, changed))
        path = self.root / "mixed.sql"
        path.write_text(valid + "SELECT 1;\n")
        with sandboxed_memory_connection(threads=1) as con:
            ref.create_table(con, self.spec)
            with self.assertRaisesRegex(ValueError, "unsupported statement"):
                ref._load_postgres_sql(con, self.spec, path)
            # The fallback sees the original file once, with no double insertion.
            self.assertEqual(con.execute("SELECT count(*) FROM events").fetchone()[0], 1)


class MaterializationTests(unittest.TestCase):
    def test_streamed_and_existing_population_paths_match_and_keep_independent_files(self):
        task = demo_task()
        pop = PopulationName.PRIMARY
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            hashes = sd.materialize_population(task, pop, root)
            initial = sd.tree_digest(root)
            self.assertEqual(hashes, sd.materialize_population(task, pop, root))
            self.assertEqual(sd.tree_digest(root), initial)
            sd.verify_population_manifest(task, pop, root)
            self.assertEqual(sd.population_drift(task, pop, root), ())
            frozen = root / "rows/orders.jsonl"
            live = root / "rendered/mongodb/orders.jsonl"
            self.assertFalse(live.samefile(frozen))
            self.assertEqual(live.read_bytes(), frozen.read_bytes())
            live.write_bytes(b"{}\n")
            self.assertEqual(hashlib.sha256(frozen.read_bytes()).hexdigest(), hashes["orders"])
            with self.assertRaisesRegex(ValueError, "inventory or digest"):
                sd.verify_population_manifest(task, pop, root)

    def test_late_generation_failure_does_not_publish_partial_or_replace_existing_files(self):
        task = demo_task()
        pop = PopulationName.DEVELOPMENT

        def fail_after_parent(*args):
            yield "customers", []
            raise sd.SourceKeyUniquenessError("duplicate child")

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for existing in (False, True):
                if existing:
                    sd.materialize_population(task, pop, root)
                initial = sd.tree_digest(root)
                with patch.object(sd, "_generated_tables", fail_after_parent):
                    with self.assertRaisesRegex(sd.SourceKeyUniquenessError, "duplicate child"):
                        sd.materialize_population(task, pop, root)
                self.assertEqual(sd.tree_digest(root), initial)

    def test_jsonl_reader_preserves_whitespace_and_refuses_extra_data(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.jsonl"
            path.write_text('  {"a": "  "}\r\n   \n\t{"b": 3}\t\n')
            self.assertEqual(list(ref._iter_jsonl(path)), [{"a": "  "}, {"b": 3}])
            path.write_text('{"a": 1} {"b": 2}\n')
            with self.assertRaisesRegex(json.JSONDecodeError, "Extra data"):
                list(ref._iter_jsonl(path))

    def test_chunked_jsonl_and_manifest_digests_equal_canonical_bytes(self):
        values = [
            {"b": i, "a": "line\n\u2028x},{y'😀" if i == 5 else "plain", "c": None}
            for i in range(13)
        ]
        with tempfile.TemporaryDirectory() as d, patch.object(sd, "_ROW_BATCH", 3):
            path = Path(d) / "table.jsonl"
            for size in (0, 1, 3, 4, 12, 13):
                rows = values[:size]
                digest = sd.write_rows({"table": rows}, path.parent)["table"]
                expected = "".join(canonical_json(r) + "\n" for r in rows).encode()
                self.assertEqual(path.read_bytes(), expected)
                self.assertEqual(digest, hashlib.sha256(expected).hexdigest())
                file_hash, logical = sd._write_jsonl(path, rows)
                self.assertEqual(file_hash, digest)
                self.assertEqual(logical, sd._logical_evidence(rows))
                with path.open(encoding="utf-8") as f:
                    self.assertEqual(
                        sd._logical_evidence(map(json.loads, f)),
                        {
                            "row_count": len(rows),
                            "sha256": hashlib.sha256(canonical_json(rows).encode()).hexdigest(),
                        },
                    )

    def test_saturated_parent_redraw_preserves_original_seed_and_last_parent(self):
        spec = TableSpec(
            name="events",
            columns=tuple(ColumnSpec(name=n, type=T.INTEGER) for n in ("org", "actor")),
            primary_key=("org", "actor"),
        )
        assignments = [[(1,)] * 16, [(100,)] * 16]
        pools = [[(i,) for i in range(1, 19)], [(i,) for i in range(100, 103)]]
        sd._enforce_fk_identity_uniqueness(
            "workshop",
            PopulationName.STRESS,
            spec,
            {"org": (0, 0), "actor": (1, 0)},
            pools,
            [list(range(len(p))) for p in pools],
            assignments,
            16,
        )
        self.assertEqual(
            [(a[0], b[0]) for a, b in zip(*assignments)],
            [
                (1, 100),
                (1, 101),
                (1, 102),
                (17, 102),
                (15, 101),
                (3, 100),
                (14, 102),
                (13, 100),
                (12, 102),
                (8, 101),
                (16, 101),
                (18, 101),
                (9, 102),
                (10, 101),
                (11, 102),
                (13, 102),
            ],
        )
