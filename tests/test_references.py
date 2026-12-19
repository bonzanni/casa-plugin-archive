import pytest

import references
from archive_server import read_reference
from mcp.server.mcpserver.exceptions import ToolError


def test_every_reference_is_readable():
    for name in references.NAMES: assert references.read(name).strip()
    with pytest.raises(ToolError): read_reference("../../etc/passwd")


@pytest.mark.parametrize("name", ["../../etc/passwd", "baseline-v2", "", "baseline-v1.md"])
def test_an_unknown_name_is_refused_with_the_valid_names(name):
    with pytest.raises(KeyError):
        references.read(name)
    with pytest.raises(ToolError) as e:
        read_reference(name)
    message = str(e.value)
    assert all(n in message for n in references.NAMES)
    assert "\n" not in message and not message.startswith("'") and message.endswith(".")


def test_corrections_is_available_by_name():
    assert "corrections" in references.NAMES
    assert read_reference("corrections").startswith("# Corrections and signed copies")
