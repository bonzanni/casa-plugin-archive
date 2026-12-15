import os
import sys

_SERVER = os.path.join(os.path.dirname(__file__), "..", "server")
# `server/` for the plugin's own modules; `server/vendor/` for its vendored
# dependencies (mcp, pymupdf, yaml). Without vendor the suite only imports
# when PYTHONPATH happens to be set externally.
sys.path.insert(0, _SERVER)
sys.path.insert(1, os.path.join(_SERVER, "vendor"))

import pytest


@pytest.fixture
def handoff(tmp_path, monkeypatch):
    """A fresh handoff root, with CASA_HANDOFF_DIR pointing at it."""
    root = tmp_path / "handoff"
    root.mkdir()
    monkeypatch.setenv("CASA_HANDOFF_DIR", str(root))
    return root
