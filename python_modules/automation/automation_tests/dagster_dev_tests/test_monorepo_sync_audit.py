import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from automation.dagster_dev.monorepo_sync.audit import (
    audit_inbound_completeness,
    audit_inbound_correctness,
    audit_outbound_correctness,
)
from automation.dagster_dev.monorepo_sync.config import SyncConfig
from automation.dagster_dev.monorepo_sync.git_helpers import get_tree_entries

PREFIX = "dagster-oss/"

INBOUND = SyncConfig(
    name="test-inbound",
    direction="inbound",
    public_repo_url="",
    public_repo_slug="dagster",
    synced_label="Dagster-RevId",
    originated_label="Internal-RevId",
    internal_path=PREFIX,
    internal_path_prefix=PREFIX,
    file_renames={"js/yarn.oss.lock": "js/yarn.lock"},
)
OUTBOUND = replace(
    INBOUND, name="test-outbound", synced_label="Internal-RevId", originated_label="Dagster-RevId"
)


@pytest.fixture
def repos(tmp_path: Path) -> tuple[Path, Path]:
    public, internal = tmp_path / "public", tmp_path / "internal"
    for repo in (public, internal):
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "master")
    _commit(public, {"a.py": "a0", "b.py": "b0", "js/yarn.lock": "y0"}, "init")
    _commit(
        internal,
        {f"{PREFIX}a.py": "a0", f"{PREFIX}b.py": "b0", f"{PREFIX}js/yarn.oss.lock": "y0"},
        "init",
    )
    return public, internal


# ########################
# ##### TESTS
# ########################


def test_get_tree_entries(repos):
    public, _ = repos
    head = _git(public, "rev-parse", "HEAD")
    (public / "a.py").chmod(0o755)
    _git(public, "add", "-A")
    _git(public, "commit", "-q", "-m", "exec bit")
    exec_head = _git(public, "rev-parse", "HEAD")

    entries = get_tree_entries(public, head, ["a.py", "missing.py"])
    assert set(entries) == {"a.py"}
    assert entries["a.py"].startswith("100644 ")
    # Same blob, different mode: entries differ.
    assert get_tree_entries(public, exec_head, ["a.py"])["a.py"].startswith("100755 ")
    assert get_tree_entries(public, "0" * 40, ["a.py"]) == {}
    assert get_tree_entries(public, head, []) == {}

    # Paths are literal: "x[1].py" must find itself, not "x1.py".
    glob_head = _commit(public, {"x[1].py": "x", "x1.py": "y"}, "glob-like name")
    assert get_tree_entries(public, glob_head, ["x[1].py"]).keys() == {"x[1].py"}


def test_outbound_correctness_ignores_source_changes_already_in_dest(repos):
    public, internal = repos
    # Public already has b1 (e.g. from an earlier inbound sync that internal missed).
    _commit(public, {"b.py": "b1"}, "public change")
    # Internal catches up on b.py while changing a.py; the export only needs a.py.
    src = _commit(internal, {f"{PREFIX}a.py": "a1", f"{PREFIX}b.py": "b1"}, "internal change")
    _commit(public, {"a.py": "a1"}, f"export\n\nInternal-RevId: {src}")
    assert (
        audit_outbound_correctness(
            public_repo=public, internal_repo=internal, config=OUTBOUND
        ).mismatches
        == []
    )

    # A mode change on the caught-up file is still a mismatch.
    (internal / PREFIX / "b.py").chmod(0o755)
    src = _commit(internal, {f"{PREFIX}a.py": "a2"}, "internal change with exec bit")
    _commit(public, {"a.py": "a2"}, f"export\n\nInternal-RevId: {src}")
    [mismatch] = audit_outbound_correctness(
        public_repo=public, internal_repo=internal, config=OUTBOUND
    ).mismatches
    assert mismatch.extra_in_source == ["b.py"]


def test_inbound_correctness_still_reports_dest_side_reverts(repos):
    public, internal = repos
    # Internal work on b.py that hasn't been exported yet...
    _commit(internal, {f"{PREFIX}b.py": "b-internal"}, "internal work")
    # ...is reverted by an inbound sync built on stale state. The reverted file now matches
    # public exactly, which must not hide it.
    src = _commit(public, {"a.py": "a1"}, "public change")
    _commit(
        internal,
        {f"{PREFIX}a.py": "a1", f"{PREFIX}b.py": "b0"},
        f"sync\n\nDagster-RevId: {src}",
    )
    [mismatch] = audit_inbound_correctness(
        public_repo=public, internal_repo=internal, config=INBOUND
    ).mismatches
    assert mismatch.extra_in_dest == ["b.py"]

    # Renamed files are never treated as already synced, even if content matches.
    src = _commit(public, {"a.py": "a2", "js/yarn.lock": "y1"}, "public change")
    _commit(internal, {f"{PREFIX}js/yarn.oss.lock": "y1"}, "internal lock catch-up")
    _commit(internal, {f"{PREFIX}a.py": "a2"}, f"sync\n\nDagster-RevId: {src}")
    mismatches = audit_inbound_correctness(
        public_repo=public, internal_repo=internal, config=INBOUND
    ).mismatches
    assert [m.extra_in_source for m in mismatches if m.source.hash == src] == [["js/yarn.lock"]]


def test_inbound_completeness_skips_known_unsynced(repos):
    public, internal = repos
    p1 = _commit(public, {"a.py": "a1"}, "p1")
    p2 = _commit(public, {"a.py": "a2"}, "p2")
    p3 = _commit(public, {"a.py": "a3"}, "p3")
    _commit(internal, {f"{PREFIX}a.py": "a1"}, f"sync\n\nDagster-RevId: {p1}")
    _commit(internal, {f"{PREFIX}a.py": "a3"}, f"sync\n\nDagster-RevId: {p3}")

    result = audit_inbound_completeness(public_repo=public, internal_repo=internal, config=INBOUND)
    assert [c.hash for c in result.missing] == [p2]

    config = replace(INBOUND, known_unsynced=[p2])
    result = audit_inbound_completeness(public_repo=public, internal_repo=internal, config=config)
    assert result.missing == []


# ########################
# ##### HELPERS
# ########################


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str) -> str:
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")
