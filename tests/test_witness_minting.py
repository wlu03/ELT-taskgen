"""Witness identity namespaces survive concurrency, nesting, and failure."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest

from elt_taskgen.generation import populations
from elt_taskgen.models import ColumnSpec, ColumnType, Relationship, TableSpec


class WitnessMintingTests(unittest.TestCase):
    column = ColumnSpec(name="id", type=ColumnType.BIGINT)

    def mint(self):
        return populations._mint(self.column, "entities", 0)

    def test_nested_scope_restores_the_outer_offset_after_failure(self):
        baseline = self.mint()
        with populations._shape_mint_offset(100):
            self.assertEqual(self.mint(), baseline + 100)
            with self.assertRaisesRegex(RuntimeError, "witness failed"):
                with populations._shape_mint_offset(200):
                    self.assertEqual(self.mint(), baseline + 200)
                    raise RuntimeError("witness failed")
            self.assertEqual(self.mint(), baseline + 100)
        self.assertEqual(self.mint(), baseline)

    def test_overlapping_threads_do_not_share_offsets(self):
        baseline = self.mint()
        entered, observed = Barrier(2), Barrier(2)

        def generate(offset):
            with populations._shape_mint_offset(offset):
                entered.wait(timeout=5)
                value = self.mint()
                observed.wait(timeout=5)
            return value, self.mint()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(generate, 100)
            second = pool.submit(generate, 200)
            self.assertEqual(first.result(timeout=10), (baseline + 100, baseline))
            self.assertEqual(second.result(timeout=10), (baseline + 200, baseline))
        self.assertEqual(self.mint(), baseline)

    def test_overlapping_async_tasks_restore_their_inherited_scope(self):
        baseline = self.mint()

        async def run():
            first_entered, second_entered = asyncio.Event(), asyncio.Event()

            async def generate(offset, entered, other):
                with populations._shape_mint_offset(offset):
                    entered.set()
                    await asyncio.wait_for(other.wait(), timeout=5)
                    value = self.mint()
                return value, self.mint()

            with populations._shape_mint_offset(50):
                results = await asyncio.gather(
                    generate(100, first_entered, second_entered),
                    generate(200, second_entered, first_entered),
                )
                self.assertEqual(self.mint(), baseline + 50)
                return results

        self.assertEqual(asyncio.run(run()), [
            (baseline + 100, baseline + 50), (baseline + 200, baseline + 50),
        ])
        self.assertEqual(self.mint(), baseline)


class GuardedIdentityTests(unittest.TestCase):
    def test_dependent_composite_keys_use_a_parent_that_can_survive_closure(self):
        def table(name, *key):
            return TableSpec(name=name, primary_key=key, columns=tuple(
                ColumnSpec(name=column, type=ColumnType.INTEGER) for column in key
            ))

        tables = (
            table("department", "id"),
            table("course", "department", "year"),
            table("exam", "year", "department", "day"),
            table("booking", "dept", "term", "date", "student"),
        )
        edges = (
            Relationship(child_table="course", child_columns=("department",),
                         parent_table="department", parent_columns=("id",)),
            Relationship(child_table="exam", child_columns=("department", "year"),
                         parent_table="course", parent_columns=("department", "year")),
            Relationship(child_table="booking", child_columns=("term", "dept", "date"),
                         parent_table="exam", parent_columns=("year", "department", "day")),
        )
        for pinned in (True, False):
            # The course witness is fixed. The first booking would require a
            # new course. The second can be preserved by minting just one exam.
            invalid = dict(dept=2, term=2020, date=7, student=91)
            valid = dict(dept=1, term=2026, date=9, student=92)
            rows = dict(department=[dict(id=1)], course=[dict(department=1, year=2026)],
                        exam=[dict(year=2026, department=1, day=8)], booking=[invalid, valid])
            populations._close_foreign_keys(
                {t.name: t for t in tables}, edges, rows, skip=lambda edge: edge is edges[0],
                pinned_columns={id(invalid): frozenset({"dept"})} if pinned else {},
            )
            self.assertEqual(rows["course"], [dict(department=1, year=2026)])
            self.assertEqual(len(rows["exam"]), 2)
            self.assertEqual(valid, dict(dept=1, term=2026, date=9, student=92))
            unresolved = populations._unresolved_keys(edges, rows)
            if pinned:
                self.assertEqual(invalid["dept"], 2)
                self.assertEqual(len(unresolved), 1)
            else:
                self.assertEqual(invalid, dict(dept=1, term=2026, date=8, student=91))
                self.assertFalse(unresolved)


if __name__ == "__main__":
    unittest.main()
