import json
from pathlib import Path

from test_server_boot import TOOLS

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_declares_the_served_tools():
    m = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    assert m["name"] == "archive" and m["license"] == "AGPL-3.0-or-later"
    assert set(m["casa"]["provides_tools"]) == {f"mcp__plugin_archive_archive__{t}" for t in TOOLS}
    contract = m["casa"]["resultContract"]
    assert contract["version"] == 1
    assert {k: v["result"] for k, v in contract["tools"].items()} == {t: "safe" for t in TOOLS}
    for absent in ("setupTool", "eraseTool", "systemRequirements"):
        assert absent not in m["casa"]
    assert m["version"] == "0.4.1"
    assert m["casa"]["protectedTools"] == [{"name": "change_keeper",
        "summary": "Make {keeper_role} ({keeper_name}) the keeper of the archive(s): {archive}"}]
    assert len(m["casa"]["protectedTools"][0]["summary"]) <= 200
