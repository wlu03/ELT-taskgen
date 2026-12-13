"""Rebuild the original Round 2 stimulus for the frozen identity checks."""

from elt_taskgen.demo_fixture import demo_task
from elt_taskgen.models import MartOpKind, TaskIR


def round_two_demo() -> TaskIR:
    """Use the original filter description, the only demo edit in fdf6e69."""
    task = demo_task()
    (mart,) = task.marts
    first, *others = mart.plan.ops
    assert first.kind == MartOpKind.FILTER
    original = first.model_copy(
        update={
            "description": (
                "Keep only orders with status = 'completed'; these are the "
                "orders in scope for every rule below."
            ),
        }
    )
    plan = mart.plan.model_copy(update={"ops": (original, *others)})
    return task.model_copy(update={"marts": (mart.model_copy(update={"plan": plan}),)})
