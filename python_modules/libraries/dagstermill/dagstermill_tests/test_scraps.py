from pathlib import Path

import nbformat
from dagstermill.scraps import read_scraps


def _scrap_output(mimetype: str, name: str, data, encoder: str) -> nbformat.NotebookNode:
    # The display output scrapbook.glue wrote, which earlier dagstermill versions produced.
    return nbformat.v4.new_output(
        "display_data",
        data={mimetype: {"name": name, "data": data, "encoder": encoder, "version": 1}},
        metadata={"scrapbook": {"name": name, "data": True, "display": False}},
    )


def test_read_scraps_reads_scrapbook_outputs_in_order(tmp_path: Path):
    notebook = nbformat.v4.new_notebook()
    first = nbformat.v4.new_code_cell("glue")
    first.outputs = [
        _scrap_output("application/scrapbook.scrap.text+json", "result", "", "text"),
        nbformat.v4.new_output("stream", name="stdout", text="not a scrap\n"),
    ]
    second = nbformat.v4.new_code_cell("glue")
    second.outputs = [
        _scrap_output("application/scrapbook.scrap.text+json", "event-a", "/tmp/event-a", "text"),
        _scrap_output("application/scrapbook.scrap.json+json", "numbers", "[1, 2]", "json"),
        _scrap_output("application/scrapbook.scrap.text+json", "event-b", "/tmp/event-b", "text"),
    ]
    notebook.cells = [nbformat.v4.new_markdown_cell("# title"), first, second]
    path = tmp_path / "executed.ipynb"
    nbformat.write(notebook, path)

    scraps = read_scraps(str(path))

    assert scraps == {
        "result": "",
        "event-a": "/tmp/event-a",
        "numbers": [1, 2],
        "event-b": "/tmp/event-b",
    }
    assert list(scraps) == ["result", "event-a", "numbers", "event-b"]
