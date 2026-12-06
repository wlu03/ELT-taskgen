"""Tests for the realistic_data_gen stage and its value domains."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from elt_taskgen.demo_fixture import demo_task
from elt_taskgen.engine import STAGE_ORDER, StageName
from elt_taskgen.generation import realistic_data_gen as rdg
from elt_taskgen.generation import source_data
from elt_taskgen.models import (
    ColumnSpec,
    ColumnType,
    PopulationName,
    RealisticDataSpec,
    TaskIR,
    ValueKind,
)

ANSWER = {
    "tables": [
        {
            "table": "customers",
            "columns": [
                {"column": "customer_name", "kind": "choice",
                 "values": ["Alice Johnson", "Bob Williams", "Carla Diaz", "Deepak Rao"]},
            ],
        },
        {
            "table": "order_items",
            "columns": [
                {"column": "quantity", "kind": "integer_range", "minimum": 1, "maximum": 12},
                {"column": "unit_price", "kind": "number_range", "minimum": 2, "maximum": 80, "step": 0.01},
                {"column": "order_id", "kind": "integer_range", "minimum": 1, "maximum": 5},
            ],
        },
    ]
}


class _Routing:
    def __init__(self, roles):
        self.roles = {name: object() for name in roles}

    def for_role(self, name):
        return type("Route", (), {"model": "test-model"})()


class _Provider:
    def __init__(self, answer, roles=(rdg.ROLE_NAME,)):
        self.routing = _Routing(roles)
        self.answer = answer
        self.calls = 0

    def complete(self, role, prompt):
        self.calls += 1
        return self.answer if isinstance(self.answer, str) else json.dumps(self.answer)


def _column(type_, name="c"):
    return ColumnSpec(name=name, type=type_)


def _task_with_text_dates(task):
    customers = task.table("customers")
    extended = customers.model_copy(update={"columns": (
        *customers.columns,
        ColumnSpec(name="signup_day", type=ColumnType.TEXT, nullable=True),
        ColumnSpec(name="last_seen", type=ColumnType.TEXT, nullable=True),
    )})
    tables = tuple(extended if t.name == "customers" else t for t in task.tables)
    populations = tuple(
        p.model_copy(update={"literal_rows": {
            table: tuple({**row, "signup_day": None, "last_seen": None} if table == "customers" else row
                         for row in rows)
            for table, rows in p.literal_rows.items()}})
        for p in task.populations
    )
    return TaskIR.model_validate_json(task.model_copy(update={
        "tables": tables, "populations": populations, "reference": None}).model_dump_json())


class AdmitColumnTests(unittest.TestCase):
    def test_kind_must_match_declared_type(self):
        with self.assertRaises(rdg.RealisticDataError):
            rdg.admit_column(_column(ColumnType.INTEGER), {"kind": "choice", "values": ["a", "b"]})

    def test_integer_range_respects_type_bounds(self):
        spec = rdg.admit_column(_column(ColumnType.INTEGER), {"kind": "integer_range", "minimum": 3, "maximum": 120})
        self.assertEqual((spec.minimum, spec.maximum), (3.0, 120.0))
        with self.assertRaises(rdg.RealisticDataError):
            rdg.admit_column(_column(ColumnType.INTEGER), {"kind": "integer_range", "minimum": 0, "maximum": 2**40})
        with self.assertRaises(rdg.RealisticDataError):
            rdg.admit_column(_column(ColumnType.INTEGER), {"kind": "integer_range", "minimum": 5, "maximum": 5})

    def test_number_step_is_rounded_to_an_exact_binary_step(self):
        self.assertEqual(rdg.exact_step(0.01, 0, 10), 0.25)
        self.assertEqual(rdg.exact_step(0.3, 0, 10), 0.5)
        self.assertEqual(rdg.exact_step(5, 0, 10), 1.0)
        self.assertEqual(rdg.exact_step(None, 1, 10), 1.0)
        self.assertEqual(rdg.exact_step(None, 0.5, 10), 0.25)
        spec = rdg.admit_column(_column(ColumnType.DECIMAL), {"kind": "number_range", "minimum": 0.2, "maximum": 25.1, "step": 0.1})
        self.assertEqual((spec.minimum, spec.maximum, spec.step), (0.25, 25.0, 0.25))

    def test_choice_values_are_checked(self):
        column = _column(ColumnType.TEXT)
        for values in (["only"], ["a", "a"], [" padded", "b"], ["line\nbreak", "b"], [1, 2]):
            with self.assertRaises(rdg.RealisticDataError, msg=values):
                rdg.admit_column(column, {"kind": "choice", "values": values})
        with self.assertRaises(rdg.RealisticDataError):
            rdg.admit_column(column, {"kind": "choice", "values": ["a", "b"], "weights": [1]})

    def test_dates_and_timestamps_need_valid_ordered_bounds(self):
        column = _column(ColumnType.TEXT)
        spec = rdg.admit_column(column, {"kind": "date_text", "start": "2020-01-01", "end": "2024-12-31"})
        self.assertIs(spec.kind, ValueKind.DATE_TEXT)
        for raw in (
            {"kind": "date_text", "start": "2024-12-31", "end": "2020-01-01"},
            {"kind": "date_text", "start": "2020-13-01", "end": "2024-01-01"},
            {"kind": "timestamp_text", "start": "2020-01-01 00:00:00", "end": "2020-01-01 00:00:30"},
            {"kind": "date_text", "start": "1900-01-01", "end": "1960-01-01"},
            {"kind": "timestamp_text", "start": "2100-01-01 00:00:00", "end": "2110-01-01 00:00:00"},
        ):
            with self.assertRaises(rdg.RealisticDataError, msg=raw):
                rdg.admit_column(column, raw)

    def test_ranges_partly_outside_the_window_are_clipped(self):
        column = _column(ColumnType.TEXT)
        spec = rdg.admit_column(column, {"kind": "date_text", "start": "1960-01-01", "end": "2002-12-31"})
        self.assertEqual((spec.start, spec.end), ("1970-01-01", "2002-12-31"))
        spec = rdg.admit_column(column, {"kind": "timestamp_text", "start": "2090-01-01 00:00:00",
                                         "end": "2120-01-01 00:00:00"})
        self.assertEqual((spec.start, spec.end), ("2090-01-01 00:00:00", "2099-12-31 23:59:59"))

    def test_code_prefix_may_start_with_a_digit_when_it_has_a_letter(self):
        column = _column(ColumnType.TEXT)
        spec = rdg.admit_column(column, {"kind": "code", "prefix": "0x", "digits": 8})
        self.assertEqual(spec.prefix, "0x")
        for prefix in ("123", "", "-a", "a b"):
            with self.assertRaises(rdg.RealisticDataError, msg=prefix):
                rdg.admit_column(column, {"kind": "code", "prefix": prefix, "digits": 8})

    def test_follows_needs_a_bounded_integer_gap(self):
        column = _column(ColumnType.TEXT)
        base = {"kind": "timestamp_text", "start": "2020-01-01 00:00:00", "end": "2020-02-01 00:00:00"}
        spec = rdg.admit_column(column, {**base, "follows": "start", "max_gap": 180})
        self.assertEqual((spec.follows, spec.max_gap), ("start", 180))
        with self.assertRaises(rdg.RealisticDataError):
            rdg.admit_column(column, {**base, "follows": "start", "max_gap": 0})
        spec = rdg.admit_column(column, {**base, "follows": "start", "max_gap": 500_000})
        self.assertEqual(spec.max_gap, rdg.MAX_GAP)


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.task = demo_task()

    def test_eligible_columns_exclude_keys_links_and_enums(self):
        eligible = {t: [c.name for c in cols] for t, cols in rdg.eligible_columns(self.task).items()}
        self.assertEqual(eligible, {"customers": ["customer_name"], "order_items": ["quantity", "unit_price"]})

    def test_admit_document_keeps_only_eligible_columns(self):
        tables, notes = rdg.admit_document(self.task, ANSWER)
        self.assertEqual([t.table for t in tables], ["customers", "order_items"])
        self.assertEqual([c.column for c in tables[1].columns], ["quantity", "unit_price"])
        self.assertTrue(any("order_id" in n for n in notes))

    def test_follows_of_a_different_family_is_dropped(self):
        task = _task_with_text_dates(self.task)
        answer = {"tables": [{"table": "customers", "columns": [
            {"column": "signup_day", "kind": "date_text", "start": "2020-01-01", "end": "2024-01-01"},
            {"column": "last_seen", "kind": "timestamp_text", "start": "2020-01-01 00:00:00",
             "end": "2024-01-01 00:00:00", "follows": "signup_day", "max_gap": 60},
        ]}]}
        tables, notes = rdg.admit_document(task, answer)
        self.assertEqual(tables[0].columns[1].follows, "")
        self.assertTrue(any("follows" in n for n in notes))

    def test_following_column_without_bounds_uses_the_earlier_columns_range(self):
        task = _task_with_text_dates(self.task)
        answer = {"tables": [{"table": "customers", "columns": [
            {"column": "signup_day", "kind": "timestamp_text", "start": "2020-01-01 00:00:00",
             "end": "2024-01-01 00:00:00"},
            {"column": "last_seen", "kind": "timestamp_text", "follows": "signup_day", "max_gap": 365},
        ], "ordered": [["signup_day", "last_seen"]]}]}
        tables, notes = rdg.admit_document(task, answer)
        self.assertEqual(notes, [])
        last_seen = tables[0].columns[1]
        self.assertEqual((last_seen.start, last_seen.end, last_seen.follows),
                         ("2020-01-01 00:00:00", "2024-01-01 00:00:00", "signup_day"))
        self.assertEqual(tables[0].ordered, (("signup_day", "last_seen"),))

    def test_document_must_be_an_object_with_tables(self):
        with self.assertRaises(rdg.RealisticDataError):
            rdg.admit_document(self.task, ["not", "an", "object"])

class SerializationTests(unittest.TestCase):
    def test_task_without_spec_serializes_and_hashes_as_before(self):
        task = demo_task()
        self.assertNotIn("realistic_data", json.loads(task.model_dump_json()))
        self.assertNotIn("realistic_data", task.canonical_dump())

    def test_spec_round_trips_and_changes_the_hash(self):
        task = demo_task()
        tables, _ = rdg.admit_document(task, ANSWER)
        spec = RealisticDataSpec(schema_sha256="0" * 64, prompt_sha256="1" * 64, tables=tables)
        with_spec = task.model_copy(update={"realistic_data": spec})
        again = TaskIR.model_validate_json(with_spec.model_dump_json())
        self.assertEqual(again.realistic_data, spec)
        self.assertNotEqual(again.content_hash(), task.content_hash())


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.task = demo_task()
        tables, _ = rdg.admit_document(self.task, ANSWER)
        spec = RealisticDataSpec(schema_sha256=rdg.schema_sha256(self.task), prompt_sha256="1" * 64, tables=tables)
        self.realistic = self.task.model_copy(update={"realistic_data": spec})

    def test_only_spec_columns_change_and_keys_links_and_nulls_are_kept(self):
        for population in (PopulationName.PRIMARY, PopulationName.STRESS):
            before = source_data.generate_rows(self.task, population)
            after = source_data.generate_rows(self.realistic, population)
            for table in before:
                self.assertEqual(len(before[table]), len(after[table]))
                changed = {"customers": {"customer_name"}, "order_items": {"quantity", "unit_price"}}.get(table, set())
                for old, new in zip(before[table], after[table]):
                    for column in old:
                        if column in changed:
                            self.assertEqual(old[column] is None, new[column] is None)
                        else:
                            self.assertEqual(old[column], new[column], (population, table, column))

    def test_values_come_from_the_admitted_domain_except_edge_cases(self):
        rows = source_data.generate_rows(self.realistic, PopulationName.PRIMARY)
        names = {r["customer_name"] for r in rows["customers"] if r["customer_name"] is not None}
        allowed = {"Alice Johnson", "Bob Williams", "Carla Diaz", "Deepak Rao"}
        self.assertTrue(allowed <= names)
        self.assertTrue(names - allowed <= set(source_data._ADVERSARIAL_TEXT_VALUES))
        prices = [r["unit_price"] for r in rows["order_items"][len(source_data._ADVERSARIAL_DECIMAL_VALUES):]
                  if r["unit_price"] is not None]
        self.assertTrue(all(2 <= p <= 80 and (p * 4) == int(p * 4) for p in prices))
        quantities = {r["quantity"] for r in rows["order_items"] if r["quantity"] is not None}
        self.assertTrue(quantities <= set(range(1, 13)))

    def test_stress_ties_use_a_palette_from_the_domain(self):
        rows = source_data.generate_rows(self.realistic, PopulationName.STRESS)
        quantities = {r["quantity"] for r in rows["order_items"] if r["quantity"] is not None}
        self.assertLessEqual(len(quantities), rdg.PALETTE_SIZE)
        self.assertTrue(quantities <= set(range(1, 13)))

    def test_generation_is_deterministic(self):
        first = source_data.generate_rows(self.realistic, PopulationName.RESAMPLED)
        second = source_data.generate_rows(self.realistic, PopulationName.RESAMPLED)
        self.assertEqual(first, second)

    def test_following_column_stays_within_its_gap(self):
        task = _task_with_text_dates(demo_task())
        answer = {"tables": [{"table": "customers", "columns": [
            {"column": "signup_day", "kind": "date_text", "start": "2020-01-01", "end": "2024-01-01"},
            {"column": "last_seen", "kind": "date_text", "start": "2020-01-01", "end": "2024-01-01",
             "follows": "signup_day", "max_gap": 30},
        ]}]}
        tables, notes = rdg.admit_document(task, answer)
        self.assertEqual(notes, [])
        spec = RealisticDataSpec(schema_sha256=rdg.schema_sha256(task), prompt_sha256="1" * 64, tables=tables)
        rows = source_data.generate_rows(task.model_copy(update={"realistic_data": spec}), PopulationName.PRIMARY)
        from datetime import date
        checked = 0
        for row in rows["customers"]:
            a, b = row["signup_day"], row["last_seen"]
            if a and b and a[:2] == "20" and b[:2] == "20" and len(a) == len(b) == 10:
                gap = (date.fromisoformat(b) - date.fromisoformat(a)).days
                self.assertTrue(0 <= gap <= 30, (a, b))
                checked += 1
        self.assertGreater(checked, 100)


class StageTests(unittest.TestCase):
    def setUp(self):
        self.task = demo_task()

    def test_stage_runs_between_contamination_pre_and_generate(self):
        order = list(STAGE_ORDER)
        self.assertEqual(order.index(StageName.REALISTIC_DATA_GEN), order.index(StageName.CONTAMINATION_PRE) + 1)
        self.assertEqual(order.index(StageName.GENERATE), order.index(StageName.REALISTIC_DATA_GEN) + 1)
        from elt_taskgen.pipeline.stages import build_stage_runners
        self.assertIn(StageName.REALISTIC_DATA_GEN, build_stage_runners(_Provider(ANSWER)))

    def test_unrouted_role_keeps_type_based_values(self):
        result = rdg.realistic_data_gen(self.task, _Provider(ANSWER, roles=()))
        self.assertFalse(result.changed)
        self.assertEqual(result.data["outcome"], "no_role")

    def test_real_rows_need_no_spec_and_no_call(self):
        populations = tuple(
            p.model_copy(update={"literal_rows": {t.name: () for t in self.task.tables}})
            for p in self.task.populations
        )
        task = self.task.model_copy(update={"populations": populations})
        provider = _Provider(ANSWER)
        result = rdg.realistic_data_gen(task, provider)
        self.assertEqual((result.changed, result.data["outcome"], provider.calls), (False, "not_needed", 0))

    def test_applied_spec_is_reused_without_a_second_call(self):
        provider = _Provider(ANSWER)
        with mock.patch.object(rdg, "verification_failure", return_value=None):
            first = rdg.realistic_data_gen(self.task, provider)
            second = rdg.realistic_data_gen(first.task, provider)
        self.assertEqual((first.data["outcome"], first.data["scope"]), ("applied", "all"))
        self.assertEqual(first.task.realistic_data.model, "test-model")
        self.assertEqual((second.changed, second.data["outcome"], provider.calls), (False, "current", 1))

    def test_failed_verification_retries_with_unread_columns_then_falls_back(self):
        provider = _Provider(ANSWER)
        with mock.patch.object(rdg, "verification_failure", side_effect=["mutant lost", None]), \
                mock.patch.object(rdg, "reference_columns", return_value=frozenset({"quantity", "unit_price"})):
            result = rdg.realistic_data_gen(self.task, provider)
        self.assertEqual(result.data["scope"], "unread")
        self.assertEqual([t.table for t in result.task.realistic_data.tables], ["customers"])
        with mock.patch.object(rdg, "verification_failure", return_value="mutant lost"):
            result = rdg.realistic_data_gen(self.task, provider)
        self.assertEqual(result.data["outcome"], "fallback")
        self.assertEqual(result.task.realistic_data.tables, ())
        self.assertIn("mutant lost", result.task.realistic_data.fallback_reason)

    def test_unreadable_answer_records_a_fallback(self):
        result = rdg.realistic_data_gen(self.task, _Provider("not json"))
        self.assertEqual(result.data["outcome"], "fallback")
        self.assertIn("unreadable", result.task.realistic_data.fallback_reason)
        rows = source_data.generate_rows(result.task, PopulationName.PRIMARY)
        self.assertEqual(rows, source_data.generate_rows(self.task, PopulationName.PRIMARY))

    def test_schema_change_makes_the_spec_stale(self):
        provider = _Provider(ANSWER)
        with mock.patch.object(rdg, "verification_failure", return_value=None):
            applied = rdg.realistic_data_gen(self.task, provider).task
            customers = applied.table("customers")
            renamed = customers.model_copy(update={"description": "changed"})
            changed = applied.model_copy(update={"tables": tuple(
                renamed if t.name == "customers" else t for t in applied.tables)})
            result = rdg.realistic_data_gen(changed, provider)
        self.assertEqual((result.data["outcome"], provider.calls), ("applied", 2))

    def test_verification_rebuilds_populations_and_the_mutant_matrix(self):
        tables, _ = rdg.admit_document(self.task, ANSWER)
        spec = RealisticDataSpec(schema_sha256=rdg.schema_sha256(self.task), prompt_sha256="1" * 64, tables=tables)
        self.assertIsNone(rdg.verification_failure(self.task.model_copy(update={"realistic_data": spec})))


if __name__ == "__main__":
    unittest.main()
