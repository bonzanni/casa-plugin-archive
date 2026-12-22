import hashlib
import json
from pathlib import Path

import pytest

import casa_handoff
import references
from archive_server import read_reference
from mcp.server.mcpserver.exceptions import ToolError


def test_every_reference_is_readable():
    for name in references.NAMES: assert references.read(name).strip()
    with pytest.raises(ToolError): read_reference("../../etc/passwd")


@pytest.mark.parametrize("name", ["../../etc/passwd", "baseline-v2", "", "baseline-v1.md"])
@pytest.mark.parametrize("as_file", [False, True])
def test_an_unknown_name_is_refused_with_the_valid_names(name, as_file):
    with pytest.raises(KeyError):
        references.read(name)
    with pytest.raises(ToolError) as e:
        read_reference(name, as_file=as_file)
    assert str(e.value) == f"There is no reference called {name!r}; the references are: {', '.join(references.NAMES)}."


@pytest.mark.parametrize("name", [n for n in references.NAMES if n != "baseline-v1"])
def test_only_the_baseline_is_handed_over(name, handoff):
    with pytest.raises(ToolError) as e:
        read_reference(name, as_file=True)
    assert str(e.value) == f"Only baseline-v1 is handed over as a file; read {name} without as_file."
    assert not list(handoff.iterdir())


@pytest.mark.parametrize("use_crlf", [False, True])
def test_the_baseline_is_handed_over_byte_for_byte(handoff, tmp_path, monkeypatch, use_crlf):
    if use_crlf:
        monkeypatch.setattr(references, "_DIR", tmp_path)
        (tmp_path / "baseline-v1.md").write_bytes(b"first line\r\nlast line")
    expected = (references._DIR / "baseline-v1.md").read_bytes()
    reply = json.loads(read_reference("baseline-v1", as_file=True))
    assert set(reply) == {"handoff_path", "sha256"}
    path = reply["handoff_path"]
    assert Path(path).relative_to(handoff).parts[0] == "archive"
    assert casa_handoff.capture(path) == ("baseline-v1.md", expected)
    assert reply["sha256"] == hashlib.sha256(expected).hexdigest()


def test_without_a_handoff_folder_only_plain_reading_works(tmp_path, monkeypatch):
    monkeypatch.setenv("CASA_HANDOFF_DIR", str(tmp_path / "missing"))
    assert read_reference("baseline-v1") == references.read("baseline-v1")
    with pytest.raises(ToolError) as e:
        read_reference("baseline-v1", as_file=True)
    assert str(e.value) == ("There is no handoff folder here, so the baseline cannot be handed over as a file. "
                            "Do not type the copy: tell the operator that it is still owed.")


def test_a_file_that_cannot_be_published_is_refused_and_never_answered_with_the_text(handoff, monkeypatch):
    def fails(*args, **kwargs):
        raise casa_handoff.HandoffError("storage_failed", "could not publish baseline-v1.md: Permission denied")
    monkeypatch.setattr(casa_handoff, "publish", fails)
    with pytest.raises(ToolError) as e:
        read_reference("baseline-v1", as_file=True)
    assert str(e.value) == "Could not publish baseline-v1.md: Permission denied."
    assert read_reference("baseline-v1") == references.read("baseline-v1")


def test_corrections_is_available_by_name():
    assert "corrections" in references.NAMES
    assert read_reference("corrections").startswith("# Corrections and signed copies")
