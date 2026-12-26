import threading
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import pytest
from dagster._core.errors import DagsterCodeLocationLoadError, DagsterCodeLocationNotFoundError
from dagster._core.remote_origin import RegisteredCodeLocationOrigin
from dagster._core.remote_representation.code_location import CodeLocation
from dagster._core.remote_representation.feature_flags import (
    CodeLocationFeatureFlags,
    get_feature_flags_for_location,
)
from dagster._core.storage.asset_check_execution_record import AssetCheckInstanceSupport
from dagster._core.workspace.context import BaseWorkspaceRequestContext, WorkspaceRequestContext
from dagster._core.workspace.workspace import (
    CodeLocationEntry,
    CodeLocationLoadStatus,
    CurrentWorkspace,
    DefinitionsSource,
)
from dagster._utils.error import SerializableErrorInfo


@pytest.fixture
def workspace_request_context() -> WorkspaceRequestContext:
    mock_loc = mock.MagicMock(spec=CodeLocation)

    error_info = SerializableErrorInfo(message="oopsie", stack=[], cls_name="Exception")
    now = time.time()
    return WorkspaceRequestContext(
        instance=mock.MagicMock(),
        current_workspace=CurrentWorkspace(
            code_location_entries={
                "loading_loc": CodeLocationEntry(
                    origin=RegisteredCodeLocationOrigin("loading_loc"),
                    code_location=None,
                    load_error=None,
                    load_status=CodeLocationLoadStatus.LOADING,
                    display_metadata={},
                    update_timestamp=now,
                    version_key=str(now),
                    definitions_source=DefinitionsSource.CODE_SERVER,
                ),
                "loaded_loc": CodeLocationEntry(
                    origin=RegisteredCodeLocationOrigin("loaded_loc"),
                    code_location=mock_loc,
                    load_error=None,
                    load_status=CodeLocationLoadStatus.LOADED,
                    display_metadata={},
                    update_timestamp=now,
                    version_key=str(now),
                    definitions_source=DefinitionsSource.CODE_SERVER,
                ),
                "error_loc": CodeLocationEntry(
                    origin=RegisteredCodeLocationOrigin("error_loc"),
                    code_location=None,
                    load_error=error_info,
                    load_status=CodeLocationLoadStatus.LOADED,
                    display_metadata={},
                    update_timestamp=now,
                    version_key=str(now),
                    definitions_source=DefinitionsSource.CODE_SERVER,
                ),
            }
        ),
        process_context=mock.MagicMock(),
        version=None,
        source=None,
        read_only=True,
    )


def test_get_code_location(workspace_request_context):
    context = workspace_request_context
    assert context.get_code_location("loaded_loc")
    with pytest.raises(DagsterCodeLocationLoadError, match="oopsie"):
        context.get_code_location("error_loc")

    with pytest.raises(
        DagsterCodeLocationNotFoundError, match="Location loading_loc is still loading"
    ):
        context.get_code_location("loading_loc")

    with pytest.raises(
        DagsterCodeLocationNotFoundError,
        match="Location missing_loc does not exist in workspace",
    ):
        context.get_code_location("missing_loc")


def _location_with_mocked_versions(dagster_library_versions: Mapping[str, str]):
    code_location = mock.MagicMock(spec=CodeLocation)
    code_location.get_dagster_library_versions = mock.MagicMock(
        return_value=dagster_library_versions
    )

    return CodeLocationEntry(
        origin=RegisteredCodeLocationOrigin("loaded_loc"),
        code_location=code_location,
        load_error=None,
        load_status=CodeLocationLoadStatus.LOADED,
        display_metadata={},
        update_timestamp=time.time(),
        version_key="test",
        definitions_source=DefinitionsSource.CODE_SERVER,
    )


def test_feature_flags(workspace_request_context):
    current_workspace = workspace_request_context.get_code_location_entries()

    error_loc = current_workspace["error_loc"]
    assert get_feature_flags_for_location(error_loc) == {
        CodeLocationFeatureFlags.SHOW_SINGLE_RUN_BACKFILL_TOGGLE: False
    }

    loading_loc = current_workspace["loading_loc"]

    assert get_feature_flags_for_location(loading_loc) == {
        CodeLocationFeatureFlags.SHOW_SINGLE_RUN_BACKFILL_TOGGLE: False
    }

    # Old version that didn't even have it set
    really_old_version_loc = _location_with_mocked_versions({})

    assert get_feature_flags_for_location(really_old_version_loc) == {
        CodeLocationFeatureFlags.SHOW_SINGLE_RUN_BACKFILL_TOGGLE: True
    }

    # old pre 1.5.0 version
    pre_10_version_loc = _location_with_mocked_versions({"dagster": "0.15.5"})

    assert get_feature_flags_for_location(pre_10_version_loc) == {
        CodeLocationFeatureFlags.SHOW_SINGLE_RUN_BACKFILL_TOGGLE: True
    }

    # old pre 1.5.0 version
    old_version_loc = _location_with_mocked_versions({"dagster": "1.4.5"})

    assert get_feature_flags_for_location(old_version_loc) == {
        CodeLocationFeatureFlags.SHOW_SINGLE_RUN_BACKFILL_TOGGLE: True
    }

    # Post 1.5.0 version
    new_version_loc = _location_with_mocked_versions({"dagster": "1.5.0"})

    assert get_feature_flags_for_location(new_version_loc) == {
        CodeLocationFeatureFlags.SHOW_SINGLE_RUN_BACKFILL_TOGGLE: False
    }

    future_version_loc = _location_with_mocked_versions({"dagster": "2.5.0"})

    assert get_feature_flags_for_location(future_version_loc) == {
        CodeLocationFeatureFlags.SHOW_SINGLE_RUN_BACKFILL_TOGGLE: False
    }

    gibberish_version = _location_with_mocked_versions({"dagster": "BLAHBLAHBLAH"})

    assert get_feature_flags_for_location(gibberish_version) == {
        CodeLocationFeatureFlags.SHOW_SINGLE_RUN_BACKFILL_TOGGLE: False
    }

    dev_version = _location_with_mocked_versions({"dagster": "1!0+dev"})

    assert get_feature_flags_for_location(dev_version) == {
        CodeLocationFeatureFlags.SHOW_SINGLE_RUN_BACKFILL_TOGGLE: False
    }


def test_get_asset_check_support_cached_per_request(
    workspace_request_context: WorkspaceRequestContext,
):
    workspace_request_context.instance.get_asset_check_support.side_effect = [
        AssetCheckInstanceSupport.NEEDS_MIGRATION,
        AssetCheckInstanceSupport.SUPPORTED,
    ]

    assert (
        workspace_request_context.get_asset_check_support()
        == AssetCheckInstanceSupport.NEEDS_MIGRATION
    )
    assert (
        workspace_request_context.get_asset_check_support()
        == AssetCheckInstanceSupport.NEEDS_MIGRATION
    )
    assert workspace_request_context.instance.get_asset_check_support.call_count == 1

    # A fresh request context queries the instance again so DB migrations between requests take effect.
    fresh_context = workspace_request_context.reset_for_test()
    assert fresh_context.get_asset_check_support() == AssetCheckInstanceSupport.SUPPORTED
    assert workspace_request_context.instance.get_asset_check_support.call_count == 2


def test_get_asset_check_support_thread_safe(workspace_request_context: WorkspaceRequestContext):
    barrier = threading.Barrier(4)

    def _slow_get_support():
        time.sleep(0.02)
        return AssetCheckInstanceSupport.SUPPORTED

    workspace_request_context.instance.get_asset_check_support.side_effect = _slow_get_support

    def _call():
        barrier.wait()
        return workspace_request_context.get_asset_check_support()

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: _call(), range(4)))

    assert results == [AssetCheckInstanceSupport.SUPPORTED] * 4
    assert workspace_request_context.instance.get_asset_check_support.call_count == 1


def test_base_workspace_request_context_get_asset_check_support_without_init():
    mock_instance = mock.MagicMock()
    mock_instance.get_asset_check_support.return_value = AssetCheckInstanceSupport.SUPPORTED

    class MinimalRequestContext(BaseWorkspaceRequestContext):
        @property
        def instance(self):
            return mock_instance

        def get_current_workspace(self):
            raise NotImplementedError

        def get_location_entry(self, name: str):
            raise NotImplementedError

        def get_code_location_statuses(self):
            raise NotImplementedError

        @property
        def process_context(self):
            raise NotImplementedError

        @property
        def version(self):
            return None

        @property
        def permissions(self):
            return {}

        def permissions_for_location(self, *, location_name: str):
            return {}

        def permissions_for_owner(self, *, owner: str):
            return {}

        def has_permission(self, permission: str) -> bool:
            return True

        def was_permission_checked(self, permission: str) -> bool:
            return False

        @property
        def records_for_run_default_limit(self):
            return None

        @property
        def loaders(self):
            return {}

    ctx = MinimalRequestContext()
    barrier = threading.Barrier(4)

    def _slow_get_support():
        time.sleep(0.02)
        return AssetCheckInstanceSupport.SUPPORTED

    mock_instance.get_asset_check_support.side_effect = _slow_get_support

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(
            executor.map(lambda _: (barrier.wait(), ctx.get_asset_check_support())[1], range(4))
        )

    assert results == [AssetCheckInstanceSupport.SUPPORTED] * 4
    assert mock_instance.get_asset_check_support.call_count == 1
