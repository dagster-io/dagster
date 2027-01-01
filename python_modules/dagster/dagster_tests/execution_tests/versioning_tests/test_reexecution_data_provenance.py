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


def _materialize_upstream(instance, value):
    dg.materialize(
        [upstream],
        instance=instance,
        resources={"io_manager": dg.fs_io_manager},
        run_config={"ops": {"upstream": {"config": {"value": value}}}},
    )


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
