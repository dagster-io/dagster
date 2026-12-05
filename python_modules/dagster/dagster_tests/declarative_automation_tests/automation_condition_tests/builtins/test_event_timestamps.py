"""Tests for event timestamp support in automation conditions.

Validates:
- TimedSubsetAutomationCondition stores timing metadata on AutomationResult
- CronTickPassedCondition produces per-partition timestamps
- NewlyUpdatedCondition produces per-partition timestamps
- SinceCondition uses TimingMetadata for precise trigger/reset resolution
- Fallback behavior when timestamps are unavailable
"""

import datetime

import dagster as dg
from dagster import AutomationCondition
from dagster._core.definitions.events import AssetKeyPartitionKey
from dagster._utils.env import environ

from dagster_tests.declarative_automation_tests.automation_condition_tests.builtins.test_dep_condition import (
    get_hardcoded_condition,
)


def test_cron_tick_passed_returns_timestamp() -> None:
    """CronTickPassedCondition should produce timing metadata (not serialized to subsets_with_metadata)."""
    condition = AutomationCondition.cron_tick_passed(cron_schedule="0 * * * *", cron_timezone="UTC")

    @dg.asset(automation_condition=condition)
    def A() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # baseline - no cron tick passed yet
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # cron tick passes — asset should be requested
    current_time = datetime.datetime(2020, 2, 2, 1, 5)
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.total_requested == 1


def test_newly_updated_returns_timestamp_unpartitioned() -> None:
    """NewlyUpdatedCondition should produce timing metadata (not serialized to subsets_with_metadata)."""
    condition = AutomationCondition.newly_updated()

    @dg.asset(automation_condition=condition)
    def A() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # baseline
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # materialize A — should be detected as newly updated
    instance.report_runless_asset_event(dg.AssetMaterialization("A"))
    current_time += datetime.timedelta(minutes=5)
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.total_requested == 1


def test_since_condition_timestamp_resolution_unpartitioned() -> None:
    """When both trigger and reset fire on the same tick, timestamps determine the winner.

    CronTickPassed returns the cron tick time, NewlyUpdated returns the materialization time.
    Since the materialization happens after the cron tick, trigger should win.
    """
    condition = AutomationCondition.newly_updated().since(
        AutomationCondition.cron_tick_passed(cron_schedule="0 * * * *", cron_timezone="UTC")
    )

    @dg.asset(automation_condition=condition)
    def A() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # baseline
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # Materialize A, then the cron tick passes — both fire in the same eval.
    # The materialization event timestamp will be from the real clock (recent),
    # while the cron tick timestamp is 2020-02-02T01:00:00. Since the
    # materialization timestamp is after the cron tick, trigger wins.
    instance.report_runless_asset_event(dg.AssetMaterialization("A"))
    current_time += datetime.timedelta(minutes=10)
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.total_requested == 1

    # Next cron tick without a new materialization — reset wins
    current_time += datetime.timedelta(hours=1)
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.total_requested == 0


def test_since_condition_timestamp_resolution_partitioned() -> None:
    """Per-partition timestamp resolution: when one partition is updated in the same
    eval as a cron tick, only that partition should remain in true_subset.
    """
    condition = AutomationCondition.newly_updated().since(
        AutomationCondition.cron_tick_passed(cron_schedule="0 * * * *", cron_timezone="UTC")
    )
    partitions_def = dg.StaticPartitionsDefinition(["1", "2"])

    @dg.asset(automation_condition=condition, partitions_def=partitions_def)
    def A() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # baseline
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # Update partition "1" and cron tick passes in the same eval
    instance.report_runless_asset_event(dg.AssetMaterialization("A", partition="1"))
    current_time += datetime.timedelta(minutes=10)
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    # Partition "1" was updated after the cron tick — trigger wins for "1"
    assert result.total_requested == 1


def test_many_partitions_uses_tick_timestamp() -> None:
    """When partition count exceeds the threshold, timing metadata should use the
    current tick timestamp for the entire subset rather than being None.

    This ensures SinceCondition still has timing data for trigger/reset resolution
    even when per-partition event timestamps are too expensive to fetch.
    """
    with environ({"DAGSTER_MAX_PARTITIONS_FOR_DA_TIMESTAMP_FETCH": "2"}):
        condition = AutomationCondition.newly_updated().since(
            AutomationCondition.cron_tick_passed(cron_schedule="0 * * * *", cron_timezone="UTC")
        )
        partitions_def = dg.StaticPartitionsDefinition(["1", "2", "3"])

        @dg.asset(automation_condition=condition, partitions_def=partitions_def)
        def A() -> None: ...

        instance = dg.DagsterInstance.ephemeral()
        current_time = datetime.datetime(2020, 2, 2, 0, 55)

        # baseline
        result = dg.evaluate_automation_conditions(
            defs=[A], instance=instance, evaluation_time=current_time
        )
        assert result.total_requested == 0

        # Update all 3 partitions (above threshold of 2), then cron tick passes.
        # With tick-timestamp fallback, trigger gets the evaluation time (1:05)
        # which is after the cron tick time (1:00), so trigger wins for all partitions.
        for pk in ["1", "2", "3"]:
            instance.report_runless_asset_event(dg.AssetMaterialization("A", partition=pk))
        current_time += datetime.timedelta(minutes=10)
        result = dg.evaluate_automation_conditions(
            defs=[A], instance=instance, cursor=result.cursor, evaluation_time=current_time
        )
        assert result.total_requested == 3


def test_since_condition_fallback_without_timestamps() -> None:
    """Without timestamps (e.g. HardcodedCondition), when both trigger and reset
    fire simultaneously, reset should win (conservative default).
    """
    trigger_condition, true_set_trigger = get_hardcoded_condition()
    reset_condition, true_set_reset = get_hardcoded_condition()
    condition = trigger_condition.since(reset_condition)
    apk = AssetKeyPartitionKey(dg.AssetKey("a"))

    @dg.asset(automation_condition=condition)
    def a(): ...

    instance = dg.DagsterInstance.ephemeral()
    evaluation_time = datetime.datetime(2024, 1, 1)

    # baseline
    result = dg.evaluate_automation_conditions(
        defs=[a], instance=instance, evaluation_time=evaluation_time
    )
    assert result.total_requested == 0

    # both trigger and reset fire — no timestamps, so reset wins
    true_set_trigger.add(apk)
    true_set_reset.add(apk)
    evaluation_time += datetime.timedelta(minutes=1)
    result = dg.evaluate_automation_conditions(
        defs=[a], instance=instance, cursor=result.cursor, evaluation_time=evaluation_time
    )
    assert result.total_requested == 0


def test_any_deps_match_propagates_timing_metadata() -> None:
    """any_deps_match(newly_updated) should propagate child timing metadata."""
    condition = AutomationCondition.any_deps_match(AutomationCondition.newly_updated())

    @dg.asset
    def A() -> None: ...

    @dg.asset(deps=[A], automation_condition=condition)
    def B() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # baseline
    result = dg.evaluate_automation_conditions(
        defs=[A, B], instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # materialize A — B should detect it via any_deps_match
    instance.report_runless_asset_event(dg.AssetMaterialization("A"))
    current_time += datetime.timedelta(minutes=5)
    result = dg.evaluate_automation_conditions(
        defs=[A, B], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.total_requested == 1


def test_since_any_deps_updated_uses_timestamps() -> None:
    """SINCE(any_deps_updated, cron_tick_passed) should use timestamps to resolve
    simultaneous trigger and reset on the same tick.
    """
    condition = AutomationCondition.any_deps_match(AutomationCondition.newly_updated()).since(
        AutomationCondition.cron_tick_passed(cron_schedule="0 * * * *", cron_timezone="UTC")
    )

    @dg.asset
    def A() -> None: ...

    @dg.asset(deps=[A], automation_condition=condition)
    def B() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # baseline
    result = dg.evaluate_automation_conditions(
        defs=[A, B], instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # Materialize dep A, then cron tick passes — both fire in same eval.
    # The materialization timestamp (real clock) is after the cron tick (2020-02-02T01:00),
    # so trigger should win via timestamp resolution.
    instance.report_runless_asset_event(dg.AssetMaterialization("A"))
    current_time += datetime.timedelta(minutes=10)
    result = dg.evaluate_automation_conditions(
        defs=[A, B], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.total_requested == 1

    # Next cron tick without new materialization — reset wins
    current_time += datetime.timedelta(hours=1)
    result = dg.evaluate_automation_conditions(
        defs=[A, B], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.total_requested == 0


def test_eager_fires_on_consecutive_dep_updates() -> None:
    """An eager asset should fire on consecutive dep updates.

    When dep A is updated twice in a row, B should be requested both times.
    On the second tick, both trigger (any_deps_updated) and reset (newly_requested)
    fire simultaneously. Without timestamps on NewlyRequestedCondition, the reset
    would win and B would not be requested. With timestamps, the materialization
    timestamp is after the previous tick timestamp, so trigger wins.
    """
    condition = AutomationCondition.any_deps_match(AutomationCondition.newly_updated()).since(
        AutomationCondition.newly_requested()
    )

    @dg.asset
    def A() -> None: ...

    @dg.asset(deps=[A], automation_condition=condition)
    def B() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # baseline
    result = dg.evaluate_automation_conditions(
        defs=[A, B], instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # First dep update — B should be requested
    instance.report_runless_asset_event(dg.AssetMaterialization("A"))
    current_time += datetime.timedelta(minutes=5)
    result = dg.evaluate_automation_conditions(
        defs=[A, B], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.total_requested == 1

    # Second dep update — B should be requested again.
    # Both trigger (newly_updated on A) and reset (newly_requested on B) fire.
    # Trigger's materialization timestamp is after reset's previous-tick timestamp,
    # so trigger wins via timestamp resolution.
    instance.report_runless_asset_event(dg.AssetMaterialization("A"))
    current_time += datetime.timedelta(minutes=5)
    result = dg.evaluate_automation_conditions(
        defs=[A, B], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.total_requested == 1


def test_any_deps_updated_since_or_reset_same_tick() -> None:
    """any_deps_updated().since(newly_requested() | newly_updated()) must propagate timing
    metadata through AND/OR operators so a later upstream update wins over an earlier
    downstream completion in the same tick, while a later downstream completion still resets.
    """
    condition = AutomationCondition.any_deps_updated().since(
        AutomationCondition.newly_requested() | AutomationCondition.newly_updated()
    )

    @dg.asset
    def upstream() -> None: ...

    @dg.asset(deps=[upstream], automation_condition=condition)
    def downstream() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[upstream, downstream])

    # Tick 1: baseline
    dg.materialize(assets=[upstream, downstream], instance=instance)
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance)
    assert result.total_requested == 0

    # Tick 2: upstream updates -> downstream requested
    dg.materialize(assets=[upstream], instance=instance, selection=[upstream])
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_num_requested(dg.AssetKey("downstream")) == 1

    # Between tick 2 and tick 3: downstream finishes first (T3), then upstream updates again (T4 > T3).
    dg.materialize(assets=[downstream], instance=instance, selection=[downstream])
    dg.materialize(assets=[upstream], instance=instance, selection=[upstream])

    # Tick 3: trigger (T4) > reset (T3), so downstream must be requested.
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_num_requested(dg.AssetKey("downstream")) == 1

    # Between tick 3 and tick 4: upstream updates first (T5), then downstream finishes (T6 > T5).
    dg.materialize(assets=[upstream], instance=instance, selection=[upstream])
    dg.materialize(assets=[downstream], instance=instance, selection=[downstream])

    # Tick 4: reset (T6) > trigger (T5), so downstream must not be requested.
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_num_requested(dg.AssetKey("downstream")) == 0


def test_stock_eager_upstream_update_after_downstream_completion_same_tick() -> None:
    """Stock AutomationCondition.eager() must request downstream when downstream finishes
    and upstream updates again within the same evaluation tick.
    """

    @dg.asset
    def upstream() -> None: ...

    @dg.asset(deps=[upstream], automation_condition=AutomationCondition.eager())
    def downstream() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[upstream, downstream])

    # Tick 1: baseline
    dg.materialize(assets=[upstream, downstream], instance=instance)
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance)
    assert result.total_requested == 0

    # Tick 2: upstream updates -> downstream requested
    dg.materialize(assets=[upstream], instance=instance, selection=[upstream])
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_num_requested(dg.AssetKey("downstream")) == 1

    # Between tick 2 and tick 3: downstream finishes (T3), then upstream updates again (T4 > T3).
    dg.materialize(assets=[downstream], instance=instance, selection=[downstream])
    dg.materialize(assets=[upstream], instance=instance, selection=[upstream])

    # Tick 3: trigger (T4) > reset (T3), so eager() must request downstream.
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_num_requested(dg.AssetKey("downstream")) == 1

    # Between tick 3 and tick 4: upstream updates (T5), then downstream finishes (T6 > T5).
    dg.materialize(assets=[upstream], instance=instance, selection=[upstream])
    dg.materialize(assets=[downstream], instance=instance, selection=[downstream])

    # Tick 4: reset (T6) > trigger (T5), so eager() must not request downstream.
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_num_requested(dg.AssetKey("downstream")) == 0


def test_eager_per_partition_same_tick_resolution() -> None:
    """Per-partition timing resolution through stock eager() when one partition has
    upstream updated after downstream completion and another has downstream updated last.
    """
    partitions_def = dg.StaticPartitionsDefinition(["p1", "p2"])

    @dg.asset(partitions_def=partitions_def)
    def upstream() -> None: ...

    @dg.asset(
        deps=[upstream],
        partitions_def=partitions_def,
        automation_condition=AutomationCondition.eager(),
    )
    def downstream() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[upstream, downstream])

    # Tick 1: baseline both partitions materialized
    for pk in ["p1", "p2"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("upstream", partition=pk))
        instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition=pk))
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance)
    assert result.total_requested == 0

    # Between tick 1 and tick 2:
    # - p1: downstream completes first, then upstream updates -> trigger wins for p1
    # - p2: upstream updates first, then downstream completes -> reset wins for p2
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition="p1"))
    instance.report_runless_asset_event(dg.AssetMaterialization("upstream", partition="p2"))
    instance.report_runless_asset_event(dg.AssetMaterialization("upstream", partition="p1"))
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition="p2"))

    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_requested_partitions(dg.AssetKey("downstream")) == {"p1"}


def test_or_reset_with_untimed_branch_falls_back_to_reset_wins() -> None:
    """When an OR reset combines a timed branch and an untimed branch, any partition matched
    by the untimed reset must still fall back conservatively to reset-wins even if another
    partition (or the same partition) also has a timed reset.
    """
    untimed_reset, true_set_untimed = get_hardcoded_condition()
    partitions_def = dg.StaticPartitionsDefinition(["p1", "p2", "p3"])

    condition = AutomationCondition.any_deps_updated().since(
        AutomationCondition.newly_updated() | untimed_reset
    )

    @dg.asset(partitions_def=partitions_def)
    def upstream() -> None: ...

    @dg.asset(deps=[upstream], partitions_def=partitions_def, automation_condition=condition)
    def downstream() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[upstream, downstream])

    # Baseline
    for pk in ["p1", "p2", "p3"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("upstream", partition=pk))
        instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition=pk))
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance)
    assert result.total_requested == 0

    # p1: timed reset only (earlier than upstream update) -> trigger wins
    # p2: untimed reset only (no timestamp) -> reset wins
    # p3: both timed reset (earlier) and untimed reset -> reset wins
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition="p1"))
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition="p3"))
    true_set_untimed.add(AssetKeyPartitionKey(dg.AssetKey("downstream"), "p2"))
    true_set_untimed.add(AssetKeyPartitionKey(dg.AssetKey("downstream"), "p3"))

    for pk in ["p1", "p2", "p3"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("upstream", partition=pk))

    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_requested_partitions(dg.AssetKey("downstream")) == {"p1"}


def test_and_condition_propagates_and_restricts_timing_metadata() -> None:
    """AND should propagate child timing metadata while restricting it to the filtered true_subset."""
    filter_cond, true_set_filter = get_hardcoded_condition()
    partitions_def = dg.StaticPartitionsDefinition(["p1", "p2"])

    condition = (AutomationCondition.newly_updated() & filter_cond).since(
        AutomationCondition.cron_tick_passed(cron_schedule="0 * * * *", cron_timezone="UTC")
    )

    @dg.asset(partitions_def=partitions_def, automation_condition=condition)
    def A() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # Both p1 and p2 are updated after the 01:00 cron tick, but filter_cond only allows p1.
    true_set_filter.add(AssetKeyPartitionKey(dg.AssetKey("A"), "p1"))
    for pk in ["p1", "p2"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("A", partition=pk))
    current_time += datetime.timedelta(minutes=10)
    result = dg.evaluate_automation_conditions(
        defs=[A], instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.get_requested_partitions(dg.AssetKey("A")) == {"p1"}

    and_result = result.results[0].child_results[0]
    assert and_result.condition.operator_type == "and"
    assert and_result.timing_metadata is not None
    covered_partitions = {
        apk.partition_key
        for sub in and_result.timing_metadata.timestamps.values()
        for apk in sub.expensively_compute_asset_partitions()
    }
    assert covered_partitions == {"p1"}


def test_wrapped_or_reset_in_and_preserves_untimed_reset_wins() -> None:
    """When an OR reset with an untimed branch is wrapped in AND with a timed sibling
    (e.g. cron_tick_passed), entities matching the untimed branch must still fall back
    to reset-wins while entities matched only by timed branches keep timestamp resolution.
    """
    untimed_reset, true_set_untimed = get_hardcoded_condition()
    partitions_def = dg.StaticPartitionsDefinition(["p1", "p2", "p3", "p4"])

    condition = AutomationCondition.any_deps_updated().since(
        (AutomationCondition.newly_updated() | untimed_reset)
        & AutomationCondition.cron_tick_passed(cron_schedule="0 * * * *", cron_timezone="UTC")
    )

    @dg.asset(partitions_def=partitions_def)
    def upstream() -> None: ...

    @dg.asset(deps=[upstream], partitions_def=partitions_def, automation_condition=condition)
    def downstream() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[upstream, downstream])
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # Baseline
    for pk in ["p1", "p2", "p3", "p4"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("upstream", partition=pk))
        instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition=pk))
    result = dg.evaluate_automation_conditions(
        defs=defs, instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # p1: timed reset only (earlier than upstream update) & cron_tick_passed -> trigger wins
    # p2: untimed reset only & cron_tick_passed -> reset wins
    # p3: both timed reset (earlier) and untimed reset & cron_tick_passed -> reset wins
    # p4: upstream updates first, then downstream completes last & cron_tick_passed -> reset wins
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition="p1"))
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition="p3"))
    true_set_untimed.add(AssetKeyPartitionKey(dg.AssetKey("downstream"), "p2"))
    true_set_untimed.add(AssetKeyPartitionKey(dg.AssetKey("downstream"), "p3"))

    for pk in ["p1", "p2", "p3", "p4"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("upstream", partition=pk))
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream", partition="p4"))

    current_time += datetime.timedelta(minutes=10)
    result = dg.evaluate_automation_conditions(
        defs=defs, instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.get_requested_partitions(dg.AssetKey("downstream")) == {"p1"}


def test_wrapped_or_reset_in_and_unpartitioned_empty_timed_branch() -> None:
    """When the timed branch of an inner OR does not fire on a tick (so the OR produces
    timing_metadata=None), wrapping it in AND with a timed sibling must still let the
    untimed reset win.
    """
    untimed_reset, true_set_untimed = get_hardcoded_condition()

    condition = AutomationCondition.any_deps_updated().since(
        (AutomationCondition.newly_updated() | untimed_reset)
        & AutomationCondition.cron_tick_passed(cron_schedule="0 * * * *", cron_timezone="UTC")
    )

    @dg.asset
    def upstream() -> None: ...

    @dg.asset(deps=[upstream], automation_condition=condition)
    def downstream() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[upstream, downstream])
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # Baseline
    instance.report_runless_asset_event(dg.AssetMaterialization("upstream"))
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream"))
    result = dg.evaluate_automation_conditions(
        defs=defs, instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # Only untimed_reset fires (newly_updated is empty), along with cron_tick_passed and upstream update.
    true_set_untimed.add(AssetKeyPartitionKey(dg.AssetKey("downstream")))
    instance.report_runless_asset_event(dg.AssetMaterialization("upstream"))

    current_time += datetime.timedelta(minutes=10)
    result = dg.evaluate_automation_conditions(
        defs=defs, instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.get_num_requested(dg.AssetKey("downstream")) == 0


def test_and_reset_with_untimed_operand_falls_back_to_reset_wins() -> None:
    """When an AND reset combines a timed operand with an untimed operand (e.g. a custom
    condition or ~missing()), the untimed operand may have transitioned after the trigger,
    so SinceCondition must conservatively let the reset win.
    """
    custom_reset, true_set_custom = get_hardcoded_condition()
    cron = AutomationCondition.cron_tick_passed(cron_schedule="0 * * * *", cron_timezone="UTC")

    @dg.asset
    def upstream() -> None: ...

    @dg.asset(
        deps=[upstream],
        automation_condition=AutomationCondition.any_deps_updated().since(custom_reset & cron),
    )
    def downstream_custom() -> None: ...

    @dg.asset(
        deps=[upstream],
        automation_condition=AutomationCondition.any_deps_updated().since(
            cron & ~AutomationCondition.missing()
        ),
    )
    def downstream_not_missing() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[upstream, downstream_custom, downstream_not_missing])
    current_time = datetime.datetime(2020, 2, 2, 0, 55)

    # Baseline: upstream and downstream_custom exist; downstream_not_missing starts missing.
    instance.report_runless_asset_event(dg.AssetMaterialization("upstream"))
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream_custom"))
    result = dg.evaluate_automation_conditions(
        defs=defs, instance=instance, evaluation_time=current_time
    )
    assert result.total_requested == 0

    # Upstream updates, custom_reset fires, and downstream_not_missing materializes after upstream
    # (making ~missing() transition from False to True after the trigger).
    true_set_custom.add(AssetKeyPartitionKey(dg.AssetKey("downstream_custom")))
    instance.report_runless_asset_event(dg.AssetMaterialization("upstream"))
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream_not_missing"))

    current_time += datetime.timedelta(minutes=10)
    result = dg.evaluate_automation_conditions(
        defs=defs, instance=instance, cursor=result.cursor, evaluation_time=current_time
    )
    assert result.get_num_requested(dg.AssetKey("downstream_custom")) == 0
    assert result.get_num_requested(dg.AssetKey("downstream_not_missing")) == 0


def test_asset_matches_and_reset_matches_all_deps_match() -> None:
    """Explicit AND of asset_matches(...) resets must preserve untimed branches consistently
    with all_deps_match(...).
    """
    untimed_reset, true_set_untimed = get_hardcoded_condition()
    partitions_def = dg.StaticPartitionsDefinition(["p1", "p2", "p3"])

    trigger_cond = AutomationCondition.any_deps_updated().allow(dg.AssetSelection.assets("trigger"))
    per_dep_reset = AutomationCondition.newly_updated() | untimed_reset
    explicit_and_reset = AutomationCondition.asset_matches(
        "reset_a", per_dep_reset
    ) & AutomationCondition.asset_matches("reset_b", per_dep_reset)

    @dg.asset(partitions_def=partitions_def)
    def trigger() -> None: ...

    @dg.asset(partitions_def=partitions_def)
    def reset_a() -> None: ...

    @dg.asset(partitions_def=partitions_def)
    def reset_b() -> None: ...

    @dg.asset(
        deps=[trigger, reset_a, reset_b],
        partitions_def=partitions_def,
        automation_condition=trigger_cond.since(explicit_and_reset),
    )
    def downstream() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[trigger, reset_a, reset_b, downstream])

    for key in ["trigger", "reset_a", "reset_b", "downstream"]:
        for pk in ["p1", "p2", "p3"]:
            instance.report_runless_asset_event(dg.AssetMaterialization(key, partition=pk))
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance)
    assert result.total_requested == 0

    # p1: timed reset only on reset_a and reset_b -> trigger wins
    # p2: untimed reset only on reset_a, timed reset on reset_b -> reset wins
    # p3: both timed and untimed reset on reset_a, timed reset on reset_b -> reset wins
    instance.report_runless_asset_event(dg.AssetMaterialization("reset_a", partition="p1"))
    instance.report_runless_asset_event(dg.AssetMaterialization("reset_a", partition="p3"))
    for pk in ["p1", "p2", "p3"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("reset_b", partition=pk))
    true_set_untimed.add(AssetKeyPartitionKey(dg.AssetKey("reset_a"), "p2"))
    true_set_untimed.add(AssetKeyPartitionKey(dg.AssetKey("reset_a"), "p3"))

    for pk in ["p1", "p2", "p3"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("trigger", partition=pk))

    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_requested_partitions(dg.AssetKey("downstream")) == {"p1"}


def test_mapped_dep_reset_preserves_untimed_branch() -> None:
    """Mapped dependency resets (any_deps_match / all_deps_match) must preserve untimed OR
    branch matches so an untimed branch still wins over a later trigger.
    """
    untimed_reset, true_set_untimed = get_hardcoded_condition()
    partitions_def = dg.StaticPartitionsDefinition(["p1", "p2", "p3"])

    trigger_cond = AutomationCondition.any_deps_updated().allow(dg.AssetSelection.assets("trigger"))
    any_reset_cond = AutomationCondition.any_deps_match(
        AutomationCondition.newly_updated() | untimed_reset
    ).allow(dg.AssetSelection.assets("reset_a"))
    all_reset_cond = AutomationCondition.all_deps_match(
        AutomationCondition.newly_updated() | untimed_reset
    ).allow(dg.AssetSelection.assets("reset_a", "reset_b"))

    @dg.asset(partitions_def=partitions_def)
    def trigger() -> None: ...

    @dg.asset(partitions_def=partitions_def)
    def reset_a() -> None: ...

    @dg.asset(partitions_def=partitions_def)
    def reset_b() -> None: ...

    @dg.asset(
        deps=[trigger, reset_a],
        partitions_def=partitions_def,
        automation_condition=trigger_cond.since(any_reset_cond),
    )
    def downstream_any() -> None: ...

    @dg.asset(
        deps=[trigger, reset_a, reset_b],
        partitions_def=partitions_def,
        automation_condition=trigger_cond.since(all_reset_cond),
    )
    def downstream_all() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[trigger, reset_a, reset_b, downstream_any, downstream_all])

    # Baseline
    for key in ["trigger", "reset_a", "reset_b", "downstream_any", "downstream_all"]:
        for pk in ["p1", "p2", "p3"]:
            instance.report_runless_asset_event(dg.AssetMaterialization(key, partition=pk))
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance)
    assert result.total_requested == 0

    # p1: timed reset only on reset_a and reset_b -> trigger wins for both downstream_any and downstream_all
    # p2: untimed reset only on reset_a, timed reset on reset_b -> reset wins for both
    # p3: both timed and untimed reset on reset_a, timed reset on reset_b -> reset wins for both
    instance.report_runless_asset_event(dg.AssetMaterialization("reset_a", partition="p1"))
    instance.report_runless_asset_event(dg.AssetMaterialization("reset_a", partition="p3"))
    for pk in ["p1", "p2", "p3"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("reset_b", partition=pk))
    true_set_untimed.add(AssetKeyPartitionKey(dg.AssetKey("reset_a"), "p2"))
    true_set_untimed.add(AssetKeyPartitionKey(dg.AssetKey("reset_a"), "p3"))

    for pk in ["p1", "p2", "p3"]:
        instance.report_runless_asset_event(dg.AssetMaterialization("trigger", partition=pk))

    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_requested_partitions(dg.AssetKey("downstream_any")) == {"p1"}
    assert result.get_requested_partitions(dg.AssetKey("downstream_all")) == {"p1"}


def test_all_deps_match_propagates_timing_metadata() -> None:
    """all_deps_match(newly_updated()).since(newly_updated()) should resolve same-tick
    trigger vs reset using the latest upstream update timestamp.
    """
    condition = AutomationCondition.all_deps_match(AutomationCondition.newly_updated()).since(
        AutomationCondition.newly_updated()
    )

    @dg.asset
    def dep_a() -> None: ...

    @dg.asset
    def dep_b() -> None: ...

    @dg.asset(deps=[dep_a, dep_b], automation_condition=condition)
    def downstream() -> None: ...

    instance = dg.DagsterInstance.ephemeral()
    defs = dg.Definitions(assets=[dep_a, dep_b, downstream])

    # Baseline
    for key in ["dep_a", "dep_b", "downstream"]:
        instance.report_runless_asset_event(dg.AssetMaterialization(key))
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance)
    assert result.total_requested == 0

    # dep_a updates, downstream completes, then dep_b updates last -> trigger wins
    instance.report_runless_asset_event(dg.AssetMaterialization("dep_a"))
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream"))
    instance.report_runless_asset_event(dg.AssetMaterialization("dep_b"))
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_num_requested(dg.AssetKey("downstream")) == 1

    # Both deps update first, then downstream completes last -> reset wins
    instance.report_runless_asset_event(dg.AssetMaterialization("dep_a"))
    instance.report_runless_asset_event(dg.AssetMaterialization("dep_b"))
    instance.report_runless_asset_event(dg.AssetMaterialization("downstream"))
    result = dg.evaluate_automation_conditions(defs=defs, instance=instance, cursor=result.cursor)
    assert result.get_num_requested(dg.AssetKey("downstream")) == 0


def test_timing_metadata_subset_with_later_timestamps_excludes_other_untimed() -> None:
    """subset_with_later_timestamps_than should directly exclude entities in other.untimed_subset
    even when called without pre-filtering by the caller.
    """
    from dagster._core.asset_graph_view.asset_graph_view import AssetGraphView
    from dagster._core.asset_graph_view.timing_metadata import TimingMetadata

    partitions_def = dg.StaticPartitionsDefinition(["p1", "p2"])

    @dg.asset(partitions_def=partitions_def)
    def A() -> None: ...

    defs = dg.Definitions(assets=[A])
    instance = dg.DagsterInstance.ephemeral()
    graph_view = AssetGraphView.for_test(defs, instance=instance)
    key = dg.AssetKey("A")

    empty = graph_view.get_empty_subset(key=key)
    p1 = graph_view.get_asset_subset_from_asset_partitions(key, {AssetKeyPartitionKey(key, "p1")})
    p2 = graph_view.get_asset_subset_from_asset_partitions(key, {AssetKeyPartitionKey(key, "p2")})
    both = p1.compute_union(p2)

    trigger_timing = TimingMetadata(timestamps={200.0: both}, untimed_subset=both)
    reset_timing = TimingMetadata(timestamps={100.0: both}, untimed_subset=p2)

    later = trigger_timing.subset_with_later_timestamps_than(reset_timing, empty=empty)
    assert {apk.partition_key for apk in later.expensively_compute_asset_partitions()} == {"p1"}
