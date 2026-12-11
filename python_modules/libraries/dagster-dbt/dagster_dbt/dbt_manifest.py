import json
import re
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any, TypeAlias, cast

import dagster._check as check
import pydantic_core

from dagster_dbt.errors import DagsterDbtManifestNotFoundError

DbtManifestParam: TypeAlias = Mapping[str, Any] | str | Path

_ERROR_LOCATION = re.compile(r" at line (\d+) column (\d+)$")


def loads_json(data: str | bytes) -> Any:
    """Parse strict JSON (no ``NaN`` or ``Infinity``).

    Invalid input raises ``json.JSONDecodeError``, so callers can catch the same error the
    standard library raises.
    """
    try:
        return pydantic_core.from_json(data, allow_inf_nan=False)
    except ValueError as exc:
        # pydantic-core reports the column in bytes of the UTF-8 input; JSONDecodeError takes a
        # character offset into the doc.
        if isinstance(data, bytes):
            raw, doc, errors = data, data.decode("utf-8", errors="replace"), "replace"
        else:
            raw, doc, errors = data.encode("utf-8", errors="surrogatepass"), data, "surrogatepass"
        message = str(exc)
        pos = 0
        if match := _ERROR_LOCATION.search(message):
            message = message[: match.start()]
            line_start = 0
            for _ in range(int(match[1]) - 1):
                newline = raw.find(b"\n", line_start)
                if newline == -1:
                    break
                line_start = newline + 1
            byte_pos = line_start + max(int(match[2]) - 1, 0)
            pos = min(len(raw[:byte_pos].decode("utf-8", errors=errors)), len(doc))
        raise json.JSONDecodeError(message, doc, pos) from exc


@cache
def read_manifest_path(manifest_path: Path) -> Mapping[str, Any]:
    """Reads a dbt manifest path and returns the parsed JSON as a dict.

    This function is cached to ensure that we don't read the same path multiple times, which
    creates multiple copies of the parsed manifest in memory.

    If we fix the fact that the manifest is held in memory instead of garbage collected, we
    can delete this cache.
    """
    if not manifest_path.exists():
        raise DagsterDbtManifestNotFoundError(f"{manifest_path} does not exist.")

    return cast("Mapping[str, Any]", loads_json(manifest_path.read_bytes()))


def validate_manifest(manifest: DbtManifestParam) -> Mapping[str, Any]:
    check.inst_param(manifest, "manifest", (Path, str, dict))

    if isinstance(manifest, str):
        manifest = Path(manifest)

    if isinstance(manifest, Path):
        # Resolve the path to ensure a consistent key for the cache
        manifest = read_manifest_path(manifest.resolve())

    return manifest
