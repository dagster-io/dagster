"""Pass string values from a running notebook back to the dagstermill process.

Values are stored as display outputs in the executed notebook, in the format scrapbook's ``text``
encoder used (``application/scrapbook.scrap.text+json``). Notebooks executed by earlier versions
of dagstermill, which used scrapbook, can still be read.
"""

import json
from typing import Any

import nbformat

SCRAP_MIMETYPE_PREFIX = "application/scrapbook.scrap."
_TEXT_SCRAP_MIMETYPE = f"{SCRAP_MIMETYPE_PREFIX}text+json"
_SCRAP_PAYLOAD_VERSION = 1


def glue(name: str, value: str) -> None:
    """Record ``value`` under ``name`` in the output of the currently executing notebook cell."""
    # deferred import: IPython is only needed inside the notebook kernel
    from IPython.display import display

    display(
        {
            _TEXT_SCRAP_MIMETYPE: {
                "name": name,
                "data": value,
                "encoder": "text",
                "version": _SCRAP_PAYLOAD_VERSION,
            }
        },
        metadata={"scrapbook": {"name": name, "data": True, "display": False}},
        raw=True,
    )


def read_scraps(notebook_path: str) -> dict[str, Any]:
    """Return the values recorded with :py:func:`glue` in an executed notebook, in notebook order.

    If a name was recorded more than once, the last value wins.
    """
    notebook = nbformat.read(notebook_path, as_version=4)
    scraps: dict[str, Any] = {}
    for cell in notebook.cells:
        for output in cell.get("outputs", []):
            for mimetype, payload in output.get("data", {}).items():
                if not mimetype.startswith(SCRAP_MIMETYPE_PREFIX):
                    continue
                if not isinstance(payload, dict) or "name" not in payload:
                    continue
                data = payload.get("data")
                if payload.get("encoder") == "json" and isinstance(data, str):
                    try:
                        data = json.loads(data)
                    except json.JSONDecodeError:
                        pass
                scraps[payload["name"]] = data
    return scraps
