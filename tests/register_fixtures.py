"""Shared register calls using the examples from the archive guide."""
import register


def started(tmp_path, monkeypatch) -> str:
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    return add("0")["state"]


def add(state, **over) -> dict:
    fields = dict(name="Test Holding BV", storage="drive", root_id="root-1",
                  place="Administration/Test Holding BV", prefix="th",
                  holds="Company papers of Test Holding BV", keeper_role="specialist:law",
                  keeper_name="Sam", as_role="resident:assistant")
    return register.register_archive(state=state, **{**fields, **over})
