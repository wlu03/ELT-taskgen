"""Check reward shortcuts against the complete stable sort and type contracts."""

import random
import unittest

from elt_taskgen.models import ColumnType, MartColumn, MartSpec
from elt_taskgen.verification import typed_comparison as typed
from elt_taskgen.verification import upstream_eval as upstream


def complete_sort(rows, mart, columns, *, use_contract):
    """Scalar oracle that always constructs the full key for every row."""
    names = {column.lower(): column for column in columns}
    keys = [names[key.lower()] for key in mart.key_columns if key.lower() in names]
    order = keys + [column for column in columns if column not in keys]
    numeric = {c: upstream._column_is_numeric([r.get(c) for r in rows]) for c in order}

    def part(name, value):
        if upstream._is_null(value):
            return (2, "")
        if use_contract:
            kind, exact = typed.column_contract(mart, name)
            if kind in (
                ColumnType.INTEGER,
                ColumnType.BIGINT,
                ColumnType.DECIMAL,
                ColumnType.FLOAT,
            ):
                parsed = typed.number(value)
                if parsed is not None:
                    return (0, parsed)
            return (1, str(value) if exact else str(value).strip().lower())
        if numeric[name]:
            return (0, upstream._numeric_value(value))
        return (1, upstream.cell_text(value).strip().lower())

    return sorted(rows, key=lambda row: tuple(part(c, row.get(c)) for c in order))


class ComparisonParityTests(unittest.TestCase):
    def test_full_sort_and_shortcut_order_the_same_rows_including_ties(self):
        rng = random.Random(91572)
        columns = ("Measure", "Title", "Key")
        numeric = (
            "1",
            "01",
            "1.00",
            "1e0",
            "-0",
            "0.00",
            "2",
            "-2",
            None,
            "NA",
            "9007199254740992",
            "9007199254740993",
            "1.000000001",
        )
        mixed = ("A ", "a", " A", "B", "b", "text", "NULL", "inF", "ß", "ss", "10_0", "")
        for i in range(200):
            keys = (("key",), ("KEY", "title"), ("TITLE",), ("title", "key"), ("unknown",))[i % 5]
            values = numeric if i % 2 else numeric + mixed
            rows = [
                {
                    "Key": str(k) if i % 3 == 1 else rng.choice(values),
                    "Title": rng.choice(mixed),
                    "Measure": rng.choice(numeric),
                }
                for k in range(rng.randrange(0, 90))
            ]
            rng.shuffle(rows)
            mart = MartSpec.model_construct(
                key_columns=keys,
                columns=tuple(
                    MartColumn(name=c, type=t, description=c)
                    for c, t in zip(
                        columns, (ColumnType.DECIMAL, ColumnType.TEXT, ColumnType.BIGINT)
                    )
                ),
            )
            for method, arg in ((upstream.sort_rows, keys), (typed.sort_rows, mart)):
                with self.subTest(iteration=i, module=method.__module__):
                    expected = complete_sort(
                        rows, mart, columns, use_contract=method is typed.sort_rows
                    )
                    actual = method(rows, arg, columns)
                    self.assertEqual(list(map(id, actual)), list(map(id, expected)))

    def test_csv_grading_preserves_escaped_text_nulls_and_full_key_precision(self):
        columns = ("id", "text", "value")
        mart = MartSpec.model_construct(
            key_columns=("id",),
            columns=tuple(
                MartColumn(name=c, type=t, description=c)
                for c, t in zip(columns, (ColumnType.BIGINT, ColumnType.TEXT, ColumnType.DECIMAL))
            ),
        )
        csv = 'id,text,value\n9007199254740993,"a,""b""\nc",7.50\n9007199254740992,,0\n'
        names, rows = upstream.parse_canonical_csv(csv)
        self.assertEqual(names, columns)
        self.assertEqual(rows[0]["text"], 'a,"b"\nc')
        self.assertIsNone(rows[1]["text"])
        actual = [dict(rows[1], text="NA"), dict(rows[0], value="7.5")]
        for compare in (upstream.compare_mart, upstream.compare_mart_upstream):
            self.assertTrue(compare(csv, actual, mart))
            for malformed in ("", "id,text,value\n1,2\n", csv + "1,2,3,4\n"):
                self.assertFalse(compare(malformed, actual, mart))
            self.assertFalse(compare(csv, [actual[0], {"id": "1"}], mart))
        actual[1]["id"] = "9007199254740992"
        self.assertFalse(upstream.compare_mart(csv, actual, mart))

    def test_equal_invalid_values_fail_numeric_contracts(self):
        for value in ("12.3", "invalid", "1e1000", "1_00", "Inf", True):
            with self.subTest(value=value):
                self.assertFalse(typed.vectors_match([value], [value], ColumnType.BIGINT))
        for value in ("1e1000", "Infinity", "10_1", "π", True):
            with self.subTest(value=value):
                self.assertFalse(typed.vectors_match([value], [value], ColumnType.DECIMAL))
        self.assertFalse(
            typed.vectors_match(["9007199254740992"], ["9007199254740993"], ColumnType.BIGINT)
        )
        self.assertFalse(typed.vectors_match(["a"], ["A"], ColumnType.TEXT, exact=True))
        self.assertTrue(typed.vectors_match(["a"], [" A "], ColumnType.TEXT))
        self.assertTrue(typed.vectors_match(["1.001"], ["1.001000001"], ColumnType.DECIMAL))
        self.assertFalse(typed.vectors_match(["1.001"], ["1.001000002"], ColumnType.DECIMAL))
