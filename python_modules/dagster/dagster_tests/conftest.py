import logging
import os
import subprocess
import sys

import dagster_shared.seven as seven
import pytest
from dagster._utils.env import environ
from dagster_test.dg_utils.utils import scrub_tox_uv_project_environment

IS_BUILDKITE = os.getenv("BUILDKITE") is not None


def pytest_configure():
    scrub_tox_uv_project_environment()


# Suggested workaround in https://bugs.python.org/issue37380 for subprocesses
# failing to open sporadically on windows after other subprocesses were closed.
# Fixed in later versions of Python but never back-ported, see the bug for details.
if seven.IS_WINDOWS and sys.version_info[0] == 3 and sys.version_info[1] == 6:
    subprocess._cleanup = lambda: None  # noqa: SLF001


@pytest.fixture(scope="session", autouse=True)
def enable_defensive_checks():
    with environ({"DAGSTER_RECORD_DEFENSIVE_CHECKS": "true"}):
        yield


@pytest.fixture
def temporary_logger_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent handlers created by configure_loggers() from leaking into other tests.

    These tests call configure_loggers() after pytest starts capturing logs.
    This replaces any capture handler pytest attached to the daemon logger.
    Previously, caplog still received records through the root logger. With
    propagation disabled, we use capsys to check stdout directly.

    capsys closes its stdout stream after the test, leaving any attached handlers
    pointing to a closed stream. Use a temporary logger registry while keeping
    the root logger intact so caplog can still capture propagated records.
    """
    monkeypatch.setattr(logging.Logger, "manager", logging.Manager(logging.root))
