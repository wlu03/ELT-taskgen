"""Compare the exact row multisets of exported warehouse replay CSVs."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path


def read_mart(
    path: Path, numeric_columns: set[str]
) -> tuple[tuple[str, ...], Counter[tuple[str | Decimal, ...]]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        headers = [column.casefold() for column in next(reader, [])]
        if not headers or "" in headers or len(set(headers)) != len(headers):
            raise ValueError(f"{path}: expected unique nonempty column names")
        unknown = sorted(numeric_columns.difference(headers))
        if unknown:
            raise ValueError(f"{path}: missing numeric columns {', '.join(unknown)}")
        columns = tuple(sorted(headers))
        positions = [headers.index(column) for column in columns]
        numeric_positions = {headers.index(column) for column in numeric_columns}
        rows: Counter[tuple[str | Decimal, ...]] = Counter()
        for row in reader:
            if len(row) != len(headers):
                raise ValueError(f"{path}: wrong field count on line {reader.line_num}")
            values: list[str | Decimal] = list(row)
            for position in numeric_positions:
                if not row[position]:
                    continue
                try:
                    number = Decimal(row[position])
                except InvalidOperation:
                    raise ValueError(
                        f"{path}: invalid numeric value on line {reader.line_num}"
                    ) from None
                if not number.is_finite():
                    raise ValueError(
                        f"{path}: nonfinite numeric value on line {reader.line_num}"
                    )
                values[position] = number
            rows[tuple(values[position] for position in positions)] += 1
    return columns, rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("replays", type=Path, nargs="+")
    parser.add_argument(
        "--numeric-column", action="append", default=[],
        help="column to compare as exact decimals, repeat for additional columns",
    )
    args = parser.parse_args()
    numeric = {column.casefold() for column in args.numeric_column}
    results = []
    try:
        expected_columns, expected_rows = read_mart(args.reference, numeric)
        for path in args.replays:
            columns, rows = read_mart(path, numeric)
            same_columns = columns == expected_columns
            results.append({
                "replay": str(path),
                "match": same_columns and rows == expected_rows,
                "rows": rows.total(),
                "missing_rows": (expected_rows - rows).total() if same_columns else None,
                "extra_rows": (rows - expected_rows).total() if same_columns else None,
                "missing_columns": sorted(set(expected_columns).difference(columns)),
                "extra_columns": sorted(set(columns).difference(expected_columns)),
            })
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps({
        "reference": str(args.reference),
        "reference_rows": expected_rows.total(),
        "replays": results,
    }, indent=2))
    return 0 if all(record["match"] for record in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
