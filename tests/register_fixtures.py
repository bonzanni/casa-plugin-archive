"""Shared register calls using the examples from the archive guide."""
import register


WORDS: dict[str, str] = {
    "stale": "the register changed", "lost": "was lost",
    "unreadable": "cannot be read", "newer": "must be updated",
    "busy": "is busy", "no_register": "keeps no register",
    "keeper_fixed": "the keeper is changed with `change_keeper`", "keeps": "it keeps",
    "name_taken": "already has that name", "prefix_taken": "already has that prefix",
    "unknown_archive": "is not registered", "nothing_to_change": "nothing to change",
    "bad_state": "is not a state", "fixed": "never change",
    "invalid": "is not valid", "cannot_write": "could not be written",
}
START_WORDS = "has been started"


def started(tmp_path, monkeypatch) -> str:
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    return add("0")["state"]


def add(state, **over) -> dict:
    fields = dict(name="Test Holding BV", storage="drive", root_id="root-1",
                  place="Administration/Test Holding BV", prefix="th",
                  holds="Company papers of Test Holding BV", keeper_role="specialist:law",
                  keeper_name="Sam", as_role="resident:assistant")
    return register.register_archive(state=state, **{**fields, **over})


def checked_bytes(data):
    """Make independently checksummed fixtures, including invalid shapes."""
    import hashlib
    import json

    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    check = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return json.dumps(dict(data, check=check), sort_keys=True, ensure_ascii=False, indent=1).encode()
