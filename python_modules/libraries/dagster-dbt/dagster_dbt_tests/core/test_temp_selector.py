"""Tests for selector file generation when selection exceeds threshold."""

import json
import shutil
import subprocess
import textwrap
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from unittest import mock

import pytest
from dagster import AssetExecutionContext, AssetKey, materialize
from dagster._core.errors import DagsterExecutionInterruptedError
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets
from dagster_dbt.asset_utils import (
    _copy_project_for_selector,
    _parse_selection_args,
    extract_runtime_selection_from_args,
)
from dagster_shared.yaml_utils import safe_load_yaml

if TYPE_CHECKING:
    from collections.abc import Generator

pytestmark = pytest.mark.dbt2


class TestParseSelectionArgs:
    """Unit tests for _parse_selection_args helper function."""

    def test_select_only(self):
        """Test parsing args with only --select."""
        args = ["--select", "model1 model2 model3"]
        select, exclude = _parse_selection_args(args)
        assert select == ["model1", "model2", "model3"]
        assert exclude is None

    def test_exclude_only(self):
        """Test parsing args with only --exclude."""
        args = ["--exclude", "model1 model2"]
        select, exclude = _parse_selection_args(args)
        assert select is None
        assert exclude == ["model1", "model2"]

    def test_select_and_exclude(self):
        """Test parsing args with both --select and --exclude."""
        args = ["--select", "model1 model2 model3", "--exclude", "model2"]
        select, exclude = _parse_selection_args(args)
        assert select == ["model1", "model2", "model3"]
        assert exclude == ["model2"]

    def test_empty_args(self):
        """Test parsing empty args."""
        args: list[str] = []
        select, exclude = _parse_selection_args(args)
        assert select is None
        assert exclude is None

    def test_selector_arg_ignored(self):
        """Test that --selector args are ignored (not parsed as select/exclude)."""
        args = ["--selector", "my_selector"]
        select, exclude = _parse_selection_args(args)
        assert select is None
        assert exclude is None


_EXISTING_SELECTORS_CONTENT = textwrap.dedent("""
selectors:
  - name: existing_selector
    definition:
      method: fqn
      value: ['model', 'large_project', 'models', 'model_0']

""").strip()

_NUM_MODELS = 20


@pytest.fixture(params=[True, False], ids=["with_existing_selectors", "without_existing_selectors"])
def large_dbt_project(tmp_path_factory, request):
    f"""Create a real dbt project with 260 models to test selector file logic.

    Creates #{_NUM_MODELS} total.
    """
    has_existing_selectors = request.param

    project_dir = tmp_path_factory.mktemp("large_dbt_project")

    # Create dbt_project.yml
    (project_dir / "dbt_project.yml").write_text(
        textwrap.dedent(
            """
        name: large_project
        config-version: 2
        version: "1.0"
        profile: large_project
        model-paths: ["models"]
        target-path: "target"
        """
        ).strip()
    )

    # Create profiles.yml
    (project_dir / "profiles.yml").write_text(
        textwrap.dedent(
            """
        large_project:
          target: dev
          outputs:
            dev:
              type: duckdb
              path: ':memory:'
              schema: main
        """
        ).strip()
    )

    if has_existing_selectors:
        (project_dir / "selectors.yml").write_text(_EXISTING_SELECTORS_CONTENT)

    # Create models directory and generate 260 simple SQL models
    models_dir = project_dir / "models"
    models_dir.mkdir()

    for i in range(_NUM_MODELS):
        model_file = models_dir / f"model_{i}.sql"
        # Each model is a simple select statement
        model_file.write_text(f"select {i} as id, 'model_{i}' as name")

    # Create empty dbt_packages directory
    (project_dir / "dbt_packages").mkdir()

    # Run dbt parse to generate manifest
    dbt = DbtCliResource(project_dir=str(project_dir), global_config_flags=["--quiet"])
    invocation = dbt.cli(["parse"]).wait()

    # Get the manifest from the invocation and return both project_dir and manifest
    manifest = invocation.get_artifact("manifest.json")

    return project_dir, manifest


def test_temp_selector_file_used_with_many_models(large_dbt_project: tuple[Path, dict], caplog):
    f"""Test that selector file is created and cleaned up when selecting models that exceed threshold.

    This test creates a real dbt project with {_NUM_MODELS} models, selects a subset of them,
    and verifies that:
    1. A selector file is created
    2. The selector file is cleaned up after the dbt invocation completes
    3. Appropriate log messages are emitted
    """
    from dagster import AssetExecutionContext, materialize
    from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

    project_dir, manifest = large_dbt_project
    has_existing_selectors = (project_dir / "selectors.yml").exists()

    # Create DbtProject for metadata
    dbt_project = DbtProject(project_dir=str(project_dir))

    @dbt_assets(manifest=manifest, project=dbt_project)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["run"], context=context).stream()

    subset_size = _NUM_MODELS - 5

    # Select 250 models (subset that exceeds threshold)
    all_keys = list(my_dbt_assets.keys)
    selected_keys = all_keys[:subset_size]

    # Materialize with subset selection - runs real dbt
    # Patch selection args threshold to 10 for testing
    with mock.patch("dagster_dbt.asset_utils._SELECTION_ARGS_THRESHOLD", 10):
        result = materialize(
            [my_dbt_assets],
            resources={"dbt": DbtCliResource(project_dir=str(project_dir))},
            selection=selected_keys,
            raise_on_error=False,
        )
    assert result.success, "Dbt run with large selection should succeed."

    # Verify logging: selector creation was logged
    creation_logged = any(
        "Executing materialization against temporary copy of DBT project" in record.message
        and f"{subset_size} resources" in record.message
        for record in caplog.records
    )
    assert creation_logged, "Should log selector creation with resource count"

    selectors_path = project_dir / "selectors.yml"
    if has_existing_selectors:
        # Verify existing selectors file was preserved
        assert selectors_path.exists(), "Existing selectors.yml should be restored."
        content = selectors_path.read_text().strip()
        assert content == _EXISTING_SELECTORS_CONTENT, (
            "Existing selectors.yml content should be unchanged."
        )


def _capture_temp_project_copies(copied: list[tuple[Path, dict[str, bool]]]):
    """Record each temp project copy as (dir, top-level names) at the moment its selectors.yml
    is written, i.e. once the copy is fully populated.
    """
    original_write_text = Path.write_text

    def intercepting_write_text(self, content, *args, **kwargs):
        if self.name == "selectors.yml":
            copy_dir = self.parent
            copied.append((copy_dir, {p.name: p.is_symlink() for p in copy_dir.iterdir()}))
        return original_write_text(self, content, *args, **kwargs)

    return mock.patch.object(Path, "write_text", intercepting_write_text)


def _seed_target_and_logs(project_dir: Path) -> None:
    """Populate target/ and logs/ with junk a long-lived project accumulates, plus a
    partial-parse file at the location dbt would reuse it from.
    """
    (project_dir / "target" / "junk.json").write_text("{}")
    (project_dir / "logs").mkdir(exist_ok=True)
    (project_dir / "logs" / "dbt.log").write_text("log")
    partial_parse = next(project_dir.glob("target/*/partial_parse.msgpack"), None)
    if partial_parse:
        shutil.copy(partial_parse, project_dir / "target" / "partial_parse.msgpack")


def test_temp_project_copy_excludes_artifacts_and_is_removed(
    large_dbt_project: tuple[Path, dict], caplog
):
    """The temp project copy links target/ and logs/ to the real project instead of copying
    them, so relative paths into them (here a DuckDB file) keep working; dbt artifacts and the
    partial-parse file go through the real target dir, metadata post-processing still works
    once the copy is gone, and the copy is gone once the invocation completes.
    """
    from dagster import AssetExecutionContext, materialize
    from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

    project_dir, manifest = large_dbt_project
    _seed_target_and_logs(project_dir)
    has_partial_parse = (project_dir / "target" / "partial_parse.msgpack").exists()
    profiles_path = project_dir / "profiles.yml"
    profiles_path.write_text(profiles_path.read_text().replace("':memory:'", "target/local.duckdb"))
    dbt_project = DbtProject(project_dir=str(project_dir))

    copied: list[tuple[Path, dict[str, bool]]] = []
    invocations: list = []

    @dbt_assets(manifest=manifest, project=dbt_project)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        invocation = dbt.cli(["run"], context=context)
        # Column metadata is fetched on worker threads after the dbt process has exited and
        # the temp copy is deleted; it must run against the real project dir.
        yield from invocation.stream().fetch_column_metadata()
        invocations.append(invocation)

    subset = list(my_dbt_assets.keys)[: _NUM_MODELS - 2]
    with (
        mock.patch("dagster_dbt.asset_utils._SELECTION_ARGS_THRESHOLD", 5),
        _capture_temp_project_copies(copied),
    ):
        result = materialize(
            [my_dbt_assets],
            resources={"dbt": DbtCliResource(project_dir=str(project_dir))},
            selection=subset,
            raise_on_error=False,
        )

    assert result.success
    assert len(copied) == 1
    temp_project_dir, is_symlink_by_name = copied[0]
    assert is_symlink_by_name["models"] is False
    assert is_symlink_by_name["dbt_project.yml"] is False
    assert is_symlink_by_name["target"] is True
    assert is_symlink_by_name["logs"] is True
    assert not temp_project_dir.exists(), "temp project copy should be removed after the run"
    # Removing the copy unlinks target/ rather than following it into the real project.
    assert (project_dir / "target" / "junk.json").exists()
    assert (project_dir / "logs" / "dbt.log").exists()
    assert (project_dir / "target" / "local.duckdb").exists()

    # The invocation points at the real project; artifacts were written there, not to the copy.
    (invocation,) = invocations
    assert invocation.project_dir == project_dir
    assert invocation.target_path.is_relative_to(project_dir)
    assert "results" in invocation.get_artifact("run_results.json")
    assert (invocation.target_path / "run_results.json").exists()
    if has_partial_parse:
        assert any("partial parsing" in record.message for record in caplog.records)


def test_copy_project_for_selector_links_output_dirs(tmp_path: Path):
    """A nested configured target path is linked (not copied) at just that dir, not its parent;
    the default target/ and logs/ dirs are linked too; .git is skipped; and removing the copy
    leaves the linked dirs intact.
    """
    from dagster_shared.utils.fs import rmtree

    project_dir = tmp_path / "project"
    for rel in ["models", "build/seeds", "build/target", "target", "logs", ".git", "dbt_packages"]:
        (project_dir / rel).mkdir(parents=True)
        (project_dir / rel / "f").write_text("")
    (project_dir / "dbt_project.yml").write_text("name: p")

    copy_dir = _copy_project_for_selector(project_dir, Path("build/target"))
    try:
        copied = {str(p.relative_to(copy_dir)) for p in copy_dir.rglob("f")}
        assert copied == {"models/f", "build/seeds/f", "dbt_packages/f"}
        for rel in ["build/target", "target", "logs"]:
            assert (copy_dir / rel).is_symlink()
            assert (copy_dir / rel).resolve() == (project_dir / rel).resolve()
            assert (copy_dir / rel / "f").exists()
        assert not (copy_dir / ".git").exists()
    finally:
        rmtree(copy_dir)
    for rel in ["build/target", "target", "logs"]:
        assert (project_dir / rel / "f").exists()

    unnormalized_project_dir = project_dir / ".." / project_dir.name
    for target_path in [Path("."), Path("target"), project_dir / "target"]:
        copy_dir = _copy_project_for_selector(unnormalized_project_dir, target_path)
        try:
            assert (copy_dir / "target").is_symlink()
            assert not (copy_dir / "build" / "target").is_symlink()
            assert (copy_dir / "build" / "target" / "f").exists()
        finally:
            rmtree(copy_dir)

    # A target path that is not a directory, or that escapes the project, gets no link.
    for target_path in [Path("missing"), Path("../elsewhere"), tmp_path / "elsewhere"]:
        copy_dir = _copy_project_for_selector(project_dir, target_path)
        try:
            assert {p.name for p in copy_dir.iterdir() if p.is_symlink()} == {"target", "logs"}
            assert not (tmp_path / "elsewhere").exists()
        finally:
            rmtree(copy_dir)


def test_temp_project_copy_removed_on_failure(large_dbt_project: tuple[Path, dict]):
    """A failing dbt process still releases the temp project copy."""
    from dagster import AssetExecutionContext, materialize
    from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

    project_dir, manifest = large_dbt_project
    dbt_project = DbtProject(project_dir=str(project_dir))

    copied: list[tuple[Path, dict[str, bool]]] = []

    @dbt_assets(manifest=manifest, project=dbt_project)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["run"], context=context).stream()

    subset = list(my_dbt_assets.keys)[: _NUM_MODELS - 2]
    with (
        mock.patch("dagster_dbt.asset_utils._SELECTION_ARGS_THRESHOLD", 5),
        _capture_temp_project_copies(copied),
    ):
        result = materialize(
            [my_dbt_assets],
            resources={
                "dbt": DbtCliResource(
                    project_dir=str(project_dir),
                    global_config_flags=["--not-a-real-dbt-flag"],
                )
            },
            selection=subset,
            raise_on_error=False,
        )

    assert not result.success
    assert len(copied) == 1
    assert not copied[0][0].exists(), "temp project copy should be removed after a failed run"


class _FakeStdout:
    """Stand-in for a Popen stdout pipe that can raise mid-stream and closes on exit."""

    def __init__(self, interrupt: bool):
        self.interrupt = interrupt
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def __iter__(self):
        yield _fake_dbt_log_line("first")
        if self.interrupt:
            raise DagsterExecutionInterruptedError()
        yield _fake_dbt_log_line("second")


def _fake_dbt_log_line(msg: str) -> bytes:
    return json.dumps({"info": {"level": "info", "name": "Note", "msg": msg}, "data": {}}).encode()


class _FakeProcess:
    """Stand-in for a running dbt process whose exit is driven by the test."""

    def __init__(self, stdout: _FakeStdout):
        self.args = ["dbt", "run"]
        self.stdout = stdout
        self.returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self.returncode = 0 if self.returncode is None else self.returncode
        return self.returncode

    def send_signal(self, _sig: int) -> None:
        self.returncode = -2


@pytest.mark.parametrize("case", ["popen_fails", "interrupted", "stream_left_early"])
def test_temp_project_copy_removed_on_abnormal_exit(tmp_path: Path, case: str):
    """The copy is removed when the process fails to start or is interrupted, and is kept
    while dbt is still running after the caller stops consuming the stream.
    """
    from dagster_dbt import DagsterDbtTranslator
    from dagster_dbt.core.dbt_cli_invocation import DbtCliInvocation
    from packaging import version

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    temp_project_dir = tmp_path / "copy"
    temp_project_dir.mkdir()
    fake_stdout = _FakeStdout(interrupt=case == "interrupted")
    fake_process = _FakeProcess(fake_stdout)

    def run_invocation() -> DbtCliInvocation:
        return DbtCliInvocation.run(
            args=["dbt", "run"],
            env={},
            manifest={},
            dagster_dbt_translator=DagsterDbtTranslator(),
            project_dir=project_dir,
            target_path=project_dir / "target",
            raise_on_error=False,
            context=None,
            adapter=None,
            cli_version=version.Version("1.12.0"),
            temp_project_dir=temp_project_dir,
        )

    if case == "popen_fails":
        with (
            mock.patch.object(subprocess, "Popen", side_effect=OSError("no dbt")),
            pytest.raises(OSError, match="no dbt"),
        ):
            run_invocation()
        assert not temp_project_dir.exists()
        return

    with mock.patch.object(subprocess, "Popen", return_value=fake_process):
        invocation = run_invocation()

    if case == "interrupted":
        with pytest.raises(DagsterExecutionInterruptedError):
            list(invocation.stream_raw_events())
        assert fake_process.returncode == -2
        assert not temp_project_dir.exists()
        return

    events = cast("Generator", invocation.stream_raw_events())
    next(events)
    events.close()
    assert temp_project_dir.exists(), "copy must outlive an abandoned stream while dbt runs"
    fake_process.returncode = 0
    invocation.wait()
    assert not temp_project_dir.exists()


def test_temp_selector_file_includes_exclude(large_dbt_project: tuple[Path, dict]):
    """Test that --exclude arguments are incorporated into the generated selectors.yml.

    This test verifies that when both --select and --exclude are present and exceed
    the threshold, the exclude is properly included in the selectors.yml definition,
    and that the excluded model is not actually materialized.
    """
    from dagster import AssetExecutionContext, AssetKey, materialize
    from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

    project_dir, manifest = large_dbt_project

    # Create DbtProject for metadata
    dbt_project = DbtProject(project_dir=str(project_dir))

    # Track the selectors.yml content that gets written
    captured_selectors: list[dict] = []
    original_write_text = Path.write_text

    def intercepting_write_text(self, content, *args, **kwargs):
        if self.name == "selectors.yml":
            captured_selectors.append(safe_load_yaml(content))
        return original_write_text(self, content, *args, **kwargs)

    # Create a large select expression that exceeds the threshold when combined with exclude
    # This simulates a user providing a large --select with --exclude
    model_names = [f"model_{i}" for i in range(_NUM_MODELS)]
    large_select = " ".join(model_names)

    @dbt_assets(manifest=manifest, project=dbt_project, select=large_select, exclude="model_0")
    def my_dbt_assets_with_exclude(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["run"], context=context).stream()

    # Materialize all assets (not a subset) - this uses default_dbt_selection
    # which includes both --select and --exclude from the decorator
    # Patch selection args threshold to a low value for testing
    with (
        mock.patch("dagster_dbt.asset_utils._SELECTION_ARGS_THRESHOLD", 5),
        mock.patch.object(Path, "write_text", intercepting_write_text),
    ):
        result = materialize(
            [my_dbt_assets_with_exclude],
            resources={"dbt": DbtCliResource(project_dir=str(project_dir))},
            raise_on_error=False,
        )

    assert result.success, "Dbt run with exclude should succeed."

    # Verify that selectors.yml was written with exclude
    assert len(captured_selectors) > 0, "selectors.yml should have been written"
    selector_content = captured_selectors[0]

    # Verify structure of generated selectors.yml
    assert "selectors" in selector_content
    assert len(selector_content["selectors"]) == 1
    selector_def = selector_content["selectors"][0]["definition"]

    # Verify union is present (from --select)
    assert "union" in selector_def, "Selector should have union key"
    union_items = selector_def["union"]

    # The union should contain all model names plus an exclude dict
    # _NUM_MODELS items + 1 exclude dict = _NUM_MODELS + 1
    assert len(union_items) == _NUM_MODELS + 1

    # Verify exclude is present as an item in the union (dbt requires this structure)
    exclude_item = union_items[-1]
    assert isinstance(exclude_item, dict), "Last union item should be exclude dict"
    assert "exclude" in exclude_item, "Should have exclude key"
    assert exclude_item["exclude"] == ["model_0"]

    # Verify the excluded model was not actually materialized
    materialized_keys = result.get_asset_materialization_events()
    materialized_asset_keys = {
        event.asset_key for event in materialized_keys if event.asset_key is not None
    }
    excluded_key = AssetKey(["large_project", "model_0"])
    assert excluded_key not in materialized_asset_keys, "model_0 should not be materialized"

    # Verify other models were materialized
    assert len(materialized_asset_keys) == _NUM_MODELS - 1, (
        f"Expected {_NUM_MODELS - 1} models to be materialized, got {len(materialized_asset_keys)}"
    )


class TestExtractRuntimeSelectionFromArgs:
    """Unit tests for extract_runtime_selection_from_args helper."""

    def test_space_separated_exclude(self):
        cleaned, selects, excludes = extract_runtime_selection_from_args(
            ["build", "--exclude", "resource_type:test"]
        )
        assert cleaned == ["build"]
        assert selects == []
        assert excludes == ["resource_type:test"]

    def test_equals_form_exclude(self):
        cleaned, _, excludes = extract_runtime_selection_from_args(
            ["build", "--exclude=resource_type:test"]
        )
        assert cleaned == ["build"]
        assert excludes == ["resource_type:test"]

    def test_multiple_exclude_flags_aggregate(self):
        cleaned, _, excludes = extract_runtime_selection_from_args(
            ["build", "--exclude", "resource_type:test", "--exclude", "tag:slow"]
        )
        assert cleaned == ["build"]
        assert excludes == ["resource_type:test", "tag:slow"]

    def test_space_separated_values_in_single_flag(self):
        cleaned, _, excludes = extract_runtime_selection_from_args(
            ["build", "--exclude", "resource_type:test tag:slow"]
        )
        assert cleaned == ["build"]
        assert excludes == ["resource_type:test", "tag:slow"]

    def test_select_short_and_long_flags(self):
        cleaned, selects, _ = extract_runtime_selection_from_args(
            ["build", "-s", "model_a", "--models", "model_b"]
        )
        assert cleaned == ["build"]
        assert selects == ["model_a", "model_b"]

    def test_select_and_exclude_together(self):
        cleaned, selects, excludes = extract_runtime_selection_from_args(
            ["build", "--select", "model_a", "--exclude", "resource_type:test"]
        )
        assert cleaned == ["build"]
        assert selects == ["model_a"]
        assert excludes == ["resource_type:test"]

    def test_vars_payload_containing_flag_string_is_preserved(self):
        # A --vars JSON payload that happens to contain "--exclude" as a string value
        # must not be mis-stripped; parsing is token-indexed so the JSON argv is opaque.
        vars_payload = '{"key": "--exclude resource_type:test"}'
        cleaned, selects, excludes = extract_runtime_selection_from_args(
            ["build", "--vars", vars_payload]
        )
        assert cleaned == ["build", "--vars", vars_payload]
        assert selects == []
        assert excludes == []

    def test_unrelated_args_untouched(self):
        cleaned, selects, excludes = extract_runtime_selection_from_args(
            ["run-operation", "my_macro", "--args", '{"k": "v"}']
        )
        assert cleaned == ["run-operation", "my_macro", "--args", '{"k": "v"}']
        assert selects == []
        assert excludes == []

    def test_empty_args(self):
        cleaned, selects, excludes = extract_runtime_selection_from_args([])
        assert cleaned == []
        assert selects == []
        assert excludes == []


def test_runtime_exclude_folded_into_generated_selector(
    large_dbt_project: tuple[Path, dict],
):
    """Runtime --exclude on dbt.cli() is merged into the generated selector yaml's exclude
    list and stripped from the dbt CLI args, so dbt does not silently ignore it.
    """
    from dagster import AssetExecutionContext, AssetKey, materialize
    from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

    project_dir, manifest = large_dbt_project
    dbt_project = DbtProject(project_dir=str(project_dir))

    captured_selectors: list[dict] = []
    captured_argv: list[list[str]] = []
    original_write_text = Path.write_text

    def intercepting_write_text(self, content, *args, **kwargs):
        if self.name == "selectors.yml":
            captured_selectors.append(safe_load_yaml(content))
        return original_write_text(self, content, *args, **kwargs)

    @dbt_assets(manifest=manifest, project=dbt_project)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        invocation = dbt.cli(
            ["run", "--exclude", "model_0"],
            context=context,
        ).wait()
        captured_argv.append(cast("list[str]", invocation.process.args))
        yield from invocation.stream()

    # Materialize an explicit subset so get_subset_selection_for_context enumerates the
    # selected resources (triggering the selector-yaml branch under the patched threshold).
    subset = list(my_dbt_assets.keys)[: _NUM_MODELS - 2]

    with (
        mock.patch("dagster_dbt.asset_utils._SELECTION_ARGS_THRESHOLD", 5),
        mock.patch.object(Path, "write_text", intercepting_write_text),
    ):
        result = materialize(
            [my_dbt_assets],
            resources={"dbt": DbtCliResource(project_dir=str(project_dir))},
            selection=subset,
            raise_on_error=False,
        )

    assert result.success, "Dbt run with runtime --exclude should succeed."
    assert captured_selectors, "A selector yaml should have been written."

    selector_def = captured_selectors[0]["selectors"][0]["definition"]
    assert "union" in selector_def
    exclude_item = selector_def["union"][-1]
    assert isinstance(exclude_item, dict)
    assert "exclude" in exclude_item
    assert "model_0" in exclude_item["exclude"], (
        "runtime --exclude value should be folded into the selector yaml"
    )

    assert captured_argv, "The dbt CLI invocation should have been captured."
    argv = captured_argv[0]
    assert "--selector" in argv, "selector flag should have been injected"
    assert "--exclude" not in argv, (
        "runtime --exclude should be stripped from dbt argv so dbt does not silently ignore it"
    )

    # The excluded model should not be materialized.
    materialized_asset_keys = {
        event.asset_key
        for event in result.get_asset_materialization_events()
        if event.asset_key is not None
    }
    assert AssetKey(["large_project", "model_0"]) not in materialized_asset_keys


def test_runtime_exclude_intersection_folded_into_generated_selector(
    large_dbt_project: tuple[Path, dict],
) -> None:
    """A runtime --exclude that is a comma intersection still excludes its nodes once it is
    folded into the generated selector, where dbt reads a plain string as a single criterion.
    """
    project_dir, manifest = large_dbt_project
    dbt_project = DbtProject(project_dir=str(project_dir))

    captured_selectors: list[dict] = []
    original_write_text = Path.write_text

    def intercepting_write_text(self: Path, content: str, *args: Any, **kwargs: Any) -> int:
        if self.name == "selectors.yml":
            captured_selectors.append(safe_load_yaml(content))
        return original_write_text(self, content, *args, **kwargs)

    @dbt_assets(manifest=manifest, project=dbt_project)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource) -> Iterator[Any]:
        yield from dbt.cli(
            ["run", "--exclude", "fqn:large_project.model_0,resource_type:model"],
            context=context,
        ).stream()

    # Leave one model out so the run is a subset (and goes through the generated selector),
    # while keeping model_0 and model_1 in it.
    subset = [key for key in my_dbt_assets.keys if key != AssetKey([f"model_{_NUM_MODELS - 1}"])]

    with (
        mock.patch("dagster_dbt.asset_utils._SELECTION_ARGS_THRESHOLD", 5),
        mock.patch.object(Path, "write_text", intercepting_write_text),
    ):
        result = materialize(
            [my_dbt_assets],
            resources={"dbt": DbtCliResource(project_dir=str(project_dir))},
            selection=subset,
            raise_on_error=False,
        )

    assert result.success
    assert captured_selectors, "A selector yaml should have been written."
    exclude_item = captured_selectors[0]["selectors"][0]["definition"]["union"][-1]
    assert exclude_item == {
        "exclude": [{"intersection": ["fqn:large_project.model_0", "resource_type:model"]}]
    }

    materialized_asset_keys = {
        event.asset_key
        for event in result.get_asset_materialization_events()
        if event.asset_key is not None
    }
    assert AssetKey(["model_0"]) not in materialized_asset_keys
    assert AssetKey(["model_1"]) in materialized_asset_keys


def test_runtime_select_folded_into_generated_selector(
    large_dbt_project: tuple[Path, dict],
):
    """Runtime --select on dbt.cli() is merged into the generated selector yaml's union
    list and stripped from the dbt CLI args, so dbt does not silently ignore it.
    """
    from dagster import AssetExecutionContext, materialize
    from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

    project_dir, manifest = large_dbt_project
    dbt_project = DbtProject(project_dir=str(project_dir))

    captured_selectors: list[dict] = []
    captured_argv: list[list[str]] = []
    original_write_text = Path.write_text

    def intercepting_write_text(self, content, *args, **kwargs):
        if self.name == "selectors.yml":
            captured_selectors.append(safe_load_yaml(content))
        return original_write_text(self, content, *args, **kwargs)

    @dbt_assets(manifest=manifest, project=dbt_project)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        invocation = dbt.cli(
            ["run", "--select", "model_0"],
            context=context,
        ).wait()
        captured_argv.append(cast("list[str]", invocation.process.args))
        yield from invocation.stream()

    subset = list(my_dbt_assets.keys)[: _NUM_MODELS - 2]

    with (
        mock.patch("dagster_dbt.asset_utils._SELECTION_ARGS_THRESHOLD", 5),
        mock.patch.object(Path, "write_text", intercepting_write_text),
    ):
        result = materialize(
            [my_dbt_assets],
            resources={"dbt": DbtCliResource(project_dir=str(project_dir))},
            selection=subset,
            raise_on_error=False,
        )

    assert result.success, "Dbt run with runtime --select should succeed."
    assert captured_selectors, "A selector yaml should have been written."

    selector_def = captured_selectors[0]["selectors"][0]["definition"]
    assert "union" in selector_def
    assert "model_0" in selector_def["union"], (
        "runtime --select value should be folded into the selector yaml union"
    )

    assert captured_argv, "The dbt CLI invocation should have been captured."
    argv = captured_argv[0]
    assert "--selector" in argv, "selector flag should have been injected"
    assert "--select" not in argv, (
        "runtime --select should be stripped from dbt argv so dbt does not silently ignore it"
    )


def test_runtime_exclude_reinjected_below_threshold(
    large_dbt_project: tuple[Path, dict],
):
    """Below the selector threshold, runtime --exclude is extracted from user args and
    re-injected into the dagster-generated selection_args. dbt still sees --exclude
    exactly once with the user's value; the user-args portion no longer contains it.
    """
    from dagster import AssetExecutionContext, materialize
    from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

    project_dir, manifest = large_dbt_project
    dbt_project = DbtProject(project_dir=str(project_dir))

    captured_argv: list[list[str]] = []

    @dbt_assets(manifest=manifest, project=dbt_project)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        invocation = dbt.cli(
            ["run", "--exclude", "model_0"],
            context=context,
        ).wait()
        captured_argv.append(cast("list[str]", invocation.process.args))
        yield from invocation.stream()

    # Threshold high enough that we stay on the non-selector path even with an enumerated subset.
    subset = list(my_dbt_assets.keys)[: _NUM_MODELS - 2]
    with mock.patch("dagster_dbt.asset_utils._SELECTION_ARGS_THRESHOLD", 10_000):
        result = materialize(
            [my_dbt_assets],
            resources={"dbt": DbtCliResource(project_dir=str(project_dir))},
            selection=subset,
            raise_on_error=False,
        )

    assert result.success
    assert captured_argv
    argv = captured_argv[0]
    assert "--selector" not in argv, "selector branch should not fire below threshold"
    # --exclude is in argv exactly once, with the user's value. If extraction had failed,
    # the count would be 2 (user's original + dagster's injected one in selection_args).
    assert argv.count("--exclude") == 1
    exclude_idx = argv.index("--exclude")
    assert argv[exclude_idx + 1] == "model_0"


def test_runtime_select_reinjected_below_threshold(
    large_dbt_project: tuple[Path, dict],
):
    """Below the selector threshold, runtime --select is extracted from user args and
    re-injected into selection_args so dbt still sees it.
    """
    from dagster import AssetExecutionContext, materialize
    from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

    project_dir, manifest = large_dbt_project
    dbt_project = DbtProject(project_dir=str(project_dir))

    captured_argv: list[list[str]] = []

    @dbt_assets(manifest=manifest, project=dbt_project)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        invocation = dbt.cli(
            ["run", "--select", "model_1"],
            context=context,
        ).wait()
        captured_argv.append(cast("list[str]", invocation.process.args))
        yield from invocation.stream()

    subset = list(my_dbt_assets.keys)[: _NUM_MODELS - 2]
    with mock.patch("dagster_dbt.asset_utils._SELECTION_ARGS_THRESHOLD", 10_000):
        result = materialize(
            [my_dbt_assets],
            resources={"dbt": DbtCliResource(project_dir=str(project_dir))},
            selection=subset,
            raise_on_error=False,
        )

    assert result.success
    assert captured_argv
    argv = captured_argv[0]
    assert "--selector" not in argv, "selector branch should not fire below threshold"
    # The runtime --select value appears in the re-injected block that precedes dagster's.
    select_positions = [i for i, tok in enumerate(argv) if tok == "--select"]
    assert select_positions, "selection_args should include --select"
    assert any("model_1" in argv[i + 1] for i in select_positions), (
        "runtime --select value should appear in the final argv"
    )


def test_runtime_exclude_preserved_for_plain_op(
    large_dbt_project: tuple[Path, dict],
):
    """A plain @op (no @dbt_assets) that passes --exclude to dbt.cli must still see
    --exclude in the final dbt argv. extract_runtime_selection_from_args strips the
    flag at the resource boundary, so the re-injection has to happen even when there
    is no asset context — otherwise the flag is silently dropped.
    """
    from dagster import OpExecutionContext, job, op
    from dagster_dbt import DbtCliResource

    project_dir, manifest = large_dbt_project

    captured_argv: list[list[str]] = []

    @op
    def my_dbt_op(context: OpExecutionContext, dbt: DbtCliResource):
        invocation = dbt.cli(
            ["run", "--exclude", "model_0"],
            context=context,
            manifest=manifest,
        ).wait()
        captured_argv.append(cast("list[str]", invocation.process.args))

    @job
    def my_dbt_job():
        my_dbt_op()

    result = my_dbt_job.execute_in_process(
        resources={"dbt": DbtCliResource(project_dir=str(project_dir))},
    )

    assert result.success
    assert captured_argv
    argv = captured_argv[0]
    assert "--selector" not in argv, "plain-op path should not enter the selector branch"
    # --exclude appears exactly once with the user's value. Without the fix, extraction
    # strips it from user args and nothing re-injects it for the assets_def-is-None path,
    # so the count is 0.
    assert argv.count("--exclude") == 1
    exclude_idx = argv.index("--exclude")
    assert argv[exclude_idx + 1] == "model_0"
