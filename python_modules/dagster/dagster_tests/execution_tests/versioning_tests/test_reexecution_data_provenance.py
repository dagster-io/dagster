"""Data provenance of materializations written by a re-execution from failure.

A graph-backed asset reuses the outputs of ops that succeeded in the parent run, so its
materialization must record the upstream data version those outputs were computed from,
not the upstream version that is current when the retry starts.
"""

import dagster as dg
from dagster._core.definitions.data_version import StaleStatus, extract_data_provenance_from_entry
from dagster._utils.test.data_versions import get_stale_status_resolver


@dg.asset(config_schema={"value": int})
def upstream(context):
    value = context.op_config["value"]
    return dg.Output(value, data_version=dg.DataVersion(str(value)))


@dg.op
def checkpoint(value):
    return value


@dg.op
def finish(context, value):
    if context.run.parent_run_id is None:
        raise dg.Failure("fail after checkpoint")
    return dg.Output(value, metadata={"seen_value": value})


@dg.op
def finish_twice(context, value):
    run = context.run
    if run.parent_run_id is None or run.parent_run_id == run.root_run_id:
        raise dg.Failure("fail in the first two attempts")
    return dg.Output(value, metadata={"seen_value": value})


@dg.graph_asset
def derived(upstream):
    return finish(checkpoint(upstream))


@dg.graph_asset
def derived_twice(upstream):
    return finish_twice(checkpoint(upstream))


@dg.asset
def single(context, upstream):
    if context.run.parent_run_id is None:
        raise dg.Failure("fail on the first attempt")
    return dg.Output(upstream, metadata={"seen_value": upstream})


def _job(asset_def):
    return dg.Definitions(
        assets=[upstream, asset_def],
        resources={"io_manager": dg.fs_io_manager},
        jobs=[
            dg.define_asset_job(
                "only_downstream",
                selection=dg.AssetSelection.assets(asset_def),
                executor_def=dg.in_process_executor,
            )
        ],
    ).resolve_job_def("only_downstream")


def derived_job():
    return _job(derived)


def derived_twice_job():
    return _job(derived_twice)


def single_job():
    return _job(single)


def _materialize_asset(instance, asset_def, value):
    dg.materialize(
        [asset_def],
        instance=instance,
        resources={"io_manager": dg.fs_io_manager},
        run_config={"ops": {asset_def.key.path[-1]: {"config": {"value": value}}}},
    )


def _materialize_upstream(instance, value):
    _materialize_asset(instance, upstream, value)


def _retry(instance, job_fn, parent_run_id, raise_on_error=True):
    return dg.execute_job(
        dg.reconstructable(job_fn),
        instance,
        reexecution_options=dg.ReexecutionOptions.from_failure(parent_run_id, instance),
        raise_on_error=raise_on_error,
    )


def _check(instance, asset_def, seen, version, status):
    entry = instance.get_latest_materialization_event(asset_def.key)
    assert entry.asset_materialization.metadata["seen_value"].value == seen
    provenance = extract_data_provenance_from_entry(entry)
    assert provenance.input_data_versions[upstream.key] == dg.DataVersion(version)
    resolver = get_stale_status_resolver(instance, [upstream, asset_def])
    assert resolver.get_status(asset_def.key) == status


def test_retry_records_the_upstream_version_the_reused_step_consumed():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        root = dg.execute_job(dg.reconstructable(derived_job), instance, raise_on_error=False)
        assert not root.success
        _materialize_upstream(instance, 2)

        retried = _retry(instance, derived_job, root.run_id)

        assert retried.success
        rerun_steps = {event.step_key for event in retried.get_step_success_events()}
        assert "derived.checkpoint" not in rerun_steps
        _check(instance, derived, seen=1, version="1", status=StaleStatus.STALE)


def test_retry_of_a_retry_keeps_the_version_from_the_first_attempt():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        root = dg.execute_job(dg.reconstructable(derived_twice_job), instance, raise_on_error=False)
        assert not root.success
        _materialize_upstream(instance, 2)
        first_retry = _retry(instance, derived_twice_job, root.run_id, raise_on_error=False)
        assert not first_retry.success
        _materialize_upstream(instance, 3)

        second_retry = _retry(instance, derived_twice_job, first_retry.run_id)

        assert second_retry.success
        _check(instance, derived_twice, seen=1, version="1", status=StaleStatus.STALE)


def test_retry_without_upstream_change_stays_fresh():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        root = dg.execute_job(dg.reconstructable(derived_job), instance, raise_on_error=False)
        assert not root.success

        assert _retry(instance, derived_job, root.run_id).success
        _check(instance, derived, seen=1, version="1", status=StaleStatus.FRESH)


def test_rerun_step_that_loads_upstream_itself_records_current_version():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        root = dg.execute_job(dg.reconstructable(single_job), instance, raise_on_error=False)
        assert not root.success
        _materialize_upstream(instance, 2)

        assert _retry(instance, single_job, root.run_id).success
        _check(instance, single, seen=2, version="2", status=StaleStatus.FRESH)


# A second upstream asset, for the case where one input is reused and another is read again.
@dg.asset(config_schema={"value": int})
def upstream_two(context):
    value = context.op_config["value"]
    return dg.Output(value, data_version=dg.DataVersion(str(value)))


@dg.op
def transform(context, value):
    if context.run.parent_run_id is None:
        raise dg.Failure("fail in transform")
    return value


@dg.op
def finish_two(context, first, second):
    return dg.Output(first, metadata={"seen_value": first, "seen_second": second})


@dg.graph_asset
def derived_two_inputs(upstream, upstream_two):
    return finish_two(checkpoint(upstream), transform(upstream_two))


def derived_two_inputs_job():
    return dg.Definitions(
        assets=[upstream, upstream_two, derived_two_inputs],
        resources={"io_manager": dg.fs_io_manager},
        jobs=[
            dg.define_asset_job(
                "only_downstream",
                selection=dg.AssetSelection.assets(derived_two_inputs),
                executor_def=dg.in_process_executor,
            )
        ],
    ).resolve_job_def("only_downstream")


def test_retry_records_current_version_for_an_input_read_again():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        _materialize_asset(instance, upstream_two, 1)
        root = dg.execute_job(
            dg.reconstructable(derived_two_inputs_job), instance, raise_on_error=False
        )
        assert not root.success
        _materialize_upstream(instance, 2)
        _materialize_asset(instance, upstream_two, 2)

        assert _retry(instance, derived_two_inputs_job, root.run_id).success

        entry = instance.get_latest_materialization_event(derived_two_inputs.key)
        metadata = entry.asset_materialization.metadata
        assert metadata["seen_value"].value == 1
        assert metadata["seen_second"].value == 2
        provenance = extract_data_provenance_from_entry(entry)
        assert provenance.input_data_versions[upstream.key] == dg.DataVersion("1")
        assert provenance.input_data_versions[upstream_two.key] == dg.DataVersion("2")


# An op between the reused output and the materialization, which re-runs in the retry.
@dg.op
def middle(context, value):
    if context.run.parent_run_id is None:
        raise dg.Failure("fail in the middle op")
    return value


@dg.graph_asset
def derived_with_middle(upstream):
    return finish(middle(checkpoint(upstream)))


def derived_with_middle_job():
    return _job(derived_with_middle)


def test_retry_through_a_rerun_op_records_the_reused_version():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        root = dg.execute_job(
            dg.reconstructable(derived_with_middle_job), instance, raise_on_error=False
        )
        assert not root.success
        _materialize_upstream(instance, 2)

        retried = _retry(instance, derived_with_middle_job, root.run_id)

        assert retried.success
        rerun_steps = {event.step_key for event in retried.get_step_success_events()}
        assert "derived_with_middle.middle" in rerun_steps
        assert "derived_with_middle.checkpoint" not in rerun_steps
        _check(instance, derived_with_middle, seen=1, version="1", status=StaleStatus.STALE)


# Two assets from one op, the second depending on the first inside the same step.
@dg.op
def precheck(value):
    return value


@dg.op(out={"out_a": dg.Out(), "out_b": dg.Out()})
def split(context, value):
    if context.run.parent_run_id is None:
        raise dg.Failure("fail in split")
    return value, value


@dg.graph(out={"out_a": dg.GraphOut(), "out_b": dg.GraphOut()})
def split_graph(upstream):
    return split(precheck(upstream))


two_output_assets = dg.AssetsDefinition.from_graph(
    split_graph,
    keys_by_output_name={
        "out_a": dg.AssetKey("first_asset"),
        "out_b": dg.AssetKey("second_asset"),
    },
    internal_asset_deps={"out_b": {dg.AssetKey("first_asset")}},
)


def two_output_job():
    return dg.Definitions(
        assets=[upstream, two_output_assets],
        resources={"io_manager": dg.fs_io_manager},
        jobs=[
            dg.define_asset_job(
                "only_downstream",
                selection=dg.AssetSelection.assets(two_output_assets),
                executor_def=dg.in_process_executor,
            )
        ],
    ).resolve_job_def("only_downstream")


def test_asset_produced_by_the_same_step_records_the_version_from_this_run():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        root = dg.execute_job(dg.reconstructable(two_output_job), instance, raise_on_error=False)
        assert not root.success
        _materialize_upstream(instance, 2)

        assert _retry(instance, two_output_job, root.run_id).success

        first = instance.get_latest_materialization_event(dg.AssetKey("first_asset"))
        second = instance.get_latest_materialization_event(dg.AssetKey("second_asset"))

        # The second asset must record the version of the first asset that this run wrote, not an
        # older one read from before the parent run.
        first_version = dg.DataVersion(first.asset_materialization.tags["dagster/data_version"])
        second_provenance = extract_data_provenance_from_entry(second)
        assert second_provenance.input_data_versions[dg.AssetKey("first_asset")] == first_version


# A manual re-execution that re-runs the reader and the materializing op while reusing the output
# between them.
@dg.op
def pass_through(value):
    return value


@dg.op
def finish_after_pass_through(context, value):
    if context.run.parent_run_id is None:
        raise dg.Failure("fail in finish")
    return dg.Output(value, metadata={"seen_value": value})


@dg.graph_asset
def derived_manual(upstream):
    return finish_after_pass_through(pass_through(checkpoint(upstream)))


def derived_manual_job():
    return _job(derived_manual)


def test_manual_reexecution_that_reuses_an_intermediate_output_records_the_old_version():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        root = dg.execute_job(
            dg.reconstructable(derived_manual_job), instance, raise_on_error=False
        )
        assert not root.success
        _materialize_upstream(instance, 2)

        # checkpoint and finish run again, the output between them is reused from the parent run
        retried = dg.execute_job(
            dg.reconstructable(derived_manual_job),
            instance,
            raise_on_error=False,
            reexecution_options=dg.ReexecutionOptions(
                parent_run_id=root.run_id,
                step_selection=[
                    "derived_manual.checkpoint",
                    "derived_manual.finish_after_pass_through",
                ],
            ),
        )

        assert retried.success
        rerun_steps = {event.step_key for event in retried.get_step_success_events()}
        assert "derived_manual.pass_through" not in rerun_steps
        _check(instance, derived_manual, seen=1, version="1", status=StaleStatus.STALE)


# The step that reads the asset has an optional output that it skipped, and a second output that
# feeds the materialization.
@dg.op(out={"optional_out": dg.Out(is_required=False), "main_out": dg.Out()})
def split_optional(context, value):
    yield dg.Output(value, "main_out")


@dg.op
def finish_after_split(context, value):
    if context.run.parent_run_id is None:
        raise dg.Failure("fail after split")
    return dg.Output(value, metadata={"seen_value": value})


@dg.graph_asset
def derived_optional(upstream):
    split = split_optional(upstream)
    return finish_after_split(split.main_out)


def derived_optional_job():
    return _job(derived_optional)


def test_reader_with_a_skipped_optional_output_records_the_old_version():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        root = dg.execute_job(
            dg.reconstructable(derived_optional_job), instance, raise_on_error=False
        )
        assert not root.success
        _materialize_upstream(instance, 2)

        assert _retry(instance, derived_optional_job, root.run_id).success
        _check(instance, derived_optional, seen=1, version="1", status=StaleStatus.STALE)


# A retry that reuses an output which a previous retry had already produced from older data.
@dg.op
def middle_fails_first(context, value):
    if context.run.parent_run_id is None:
        raise dg.Failure("fail in the middle op")
    return value


@dg.op
def finish_fails_twice(context, value):
    run = context.run
    if run.parent_run_id is None or run.parent_run_id == run.root_run_id:
        raise dg.Failure("fail in the first two attempts")
    return dg.Output(value, metadata={"seen_value": value})


@dg.graph_asset
def derived_three_attempts(upstream):
    return finish_fails_twice(middle_fails_first(checkpoint(upstream)))


def derived_three_attempts_job():
    return _job(derived_three_attempts)


def test_second_retry_that_reuses_a_retry_output_keeps_the_original_version():
    with dg.instance_for_test() as instance:
        _materialize_upstream(instance, 1)
        root = dg.execute_job(
            dg.reconstructable(derived_three_attempts_job), instance, raise_on_error=False
        )
        assert not root.success
        _materialize_upstream(instance, 2)

        first_retry = _retry(
            instance, derived_three_attempts_job, root.run_id, raise_on_error=False
        )
        assert not first_retry.success
        _materialize_upstream(instance, 3)

        second_retry = _retry(instance, derived_three_attempts_job, first_retry.run_id)

        assert second_retry.success
        rerun_steps = {event.step_key for event in second_retry.get_step_success_events()}
        assert "derived_three_attempts.middle_fails_first" not in rerun_steps
        _check(instance, derived_three_attempts, seen=1, version="1", status=StaleStatus.STALE)
