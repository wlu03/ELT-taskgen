from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from tools.elt_bench.compare_replays import read_mart


class ReplayMartTests(unittest.TestCase):
    def test_native_header_case_and_decimal_scale_align_with_duckdb(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            duckdb = Path(directory) / "duckdb.csv"
            native = Path(directory) / "native.csv"
            duckdb.write_text(
                "label,measure\n001,123456789012345678901234567890.123\nNA,0\n",
                encoding="utf-8",
            )
            native.write_text(
                "MEASURE,LABEL\n0.0,NA\n123456789012345678901234567890.12300,001\n",
                encoding="utf-8",
            )
            expected = read_mart(duckdb, {"measure"})
            self.assertEqual(expected, read_mart(native, {"measure"}))

            for changed in (
                "0.0,NA\n0,NA\n123456789012345678901234567890.12300,001\n",
                "0.0,NA\n123456789012345678901234567890.124,001\n",
                "0.0,NA\n123456789012345678901234567890.12300,1\n",
            ):
                with self.subTest(rows=changed):
                    native.write_text("MEASURE,LABEL\n" + changed, encoding="utf-8")
                    self.assertNotEqual(expected, read_mart(native, {"measure"}))

    def test_case_colliding_column_names_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "ambiguous.csv"
            csv_path.write_text("ID,id\n1,2\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unique nonempty column names"):
                read_mart(csv_path, set())
