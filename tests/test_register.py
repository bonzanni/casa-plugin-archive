"""Register reads and archive registration through the local rules module."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

import register
import register_store as store
from register_fixtures import START_WORDS, WORDS, add, checked_bytes, started

LAW = "specialist:law"
FINANCE = "specialist:finance"
CALLER = "resident:assistant"
NAME = "Test Holding BV"
OTHER = dict(name="Other", root_id="root-2", prefix="ot", place="Administration/Other")


def one_sentence(message: str) -> str:
    assert message and "\n" not in message and "Traceback" not in message
    assert "Error" not in message and message[0].isupper() and message.endswith(".")
    assert message.count(".") == 1
    return message


def refused(kind, call, *args, **kwargs):
    folder = store.folder()
    path = folder / store.FILE if folder else None
    before = path.read_bytes() if path and path.exists() else None
    with pytest.raises(store.RegisterError) as e:
        call(*args, **kwargs)
    assert e.value.kind == kind
    assert WORDS[kind] in e.value.message
    assert (path.read_bytes() if path and path.exists() else None) == before
    return one_sentence(e.value.message)


@pytest.fixture
def state(tmp_path, monkeypatch):
    return add(started(tmp_path, monkeypatch))["state"]


def update(state, **fields):
    return register.register_archive(storage="drive", root_id="root-1", as_role=CALLER,
                                     state=state, **fields)


def test_no_data_folder_means_no_register(monkeypatch):
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA", raising=False)
    result = register.archives(LAW)
    assert result["register"] == "none" and "state" not in result
    assert "no register" in result["next"][0] and "GUIDE" in result["next"][0]
    assert "keeper" in result["next"][0]
    refused("no_register", add, "0")


def test_archives_on_an_empty_folder_is_empty_state_0_and_creates_no_file(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    result = register.archives(LAW)
    assert result["register"] == "empty" and result["state"] == "0"
    assert result["archives"] == result["agents"] == []
    assert store.read(tmp_path) is None and not list(tmp_path.iterdir())


@pytest.mark.parametrize("condition", ["ok", "unreadable", "newer"])
def test_archives_never_writes(tmp_path, state, condition):
    path = tmp_path / store.FILE
    if condition == "unreadable":
        path.write_bytes(b"{")
    if condition == "newer":
        path.write_text(json.dumps(dict(store.read(tmp_path), register=2)))
    (tmp_path / store.LOCK).unlink()
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert register.archives(LAW)["register"] == condition
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_a_first_write_on_0_starts_the_register_and_adds_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    result = add("0")
    data = store.read(tmp_path)
    assert data["archives"] == data["agents"] == data["changes"] == []
    assert result == dict(started=True, added=False, changed=[], archive=None,
                          state=store.state_of(data), note=result["note"])
    assert result["state"].endswith("-0-0")
    assert START_WORDS in result["note"]
    note = one_sentence(result["note"]).lower()
    assert all(word in note for word in ("empty", "started", "lost", "operator", "again", "state"))


def test_archives_after_a_start_is_empty_with_the_new_state_and_that_state_adds_the_first_archive(tmp_path, monkeypatch):
    first = started(tmp_path, monkeypatch)
    result = register.archives(LAW)
    assert result["register"] == "empty" and result["state"] == first != "0"
    assert add(result["state"])["added"]
    assert store.read(tmp_path)["archives"][0]["name"] == NAME


def test_the_same_call_with_the_new_state_adds_the_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(register, "today", lambda: "2026-12-20")
    result = add(started(tmp_path, monkeypatch))
    data = store.read(tmp_path)
    entry = dict(name=NAME, storage="drive", root_id="root-1", place="Administration/Test Holding BV",
                 prefix="th", holds="Company papers of Test Holding BV", keeper_role=LAW,
                 keeper_name="Sam", added="2026-12-20", keeper_since="2026-12-20", status="active")
    assert data["archives"] == [entry] and result["archive"] == entry
    assert result["added"] and not result["started"] and result["changed"] == []
    one_sentence(result["note"])
    assert data["revision"] == data["access_revision"] == 1
    assert result["state"] == f"{data['generation']}-1-0"
    assert data["agents"] == [dict(role=LAW, name="Sam", archives=[NAME])]
    change, = data["changes"]
    assert change["on"] == "2026-12-20" and change["by"] == CALLER and NAME in change["what"]


def test_a_write_on_0_when_a_register_exists_is_stale(tmp_path, monkeypatch):
    started(tmp_path, monkeypatch)
    refused("stale", add, "0")
    assert store.read(tmp_path)["archives"] == []


def test_a_state_from_a_lost_register_is_refused(tmp_path, state):
    (tmp_path / store.FILE).unlink()
    refused("lost", add, state)
    fresh = add("0")
    assert fresh["started"] and fresh["state"].split("-")[0] != state.split("-")[0]
    refused("stale", add, state)
    add(fresh["state"])
    refused("stale", add, state, **OTHER)


def test_an_addition_prepared_before_a_loss_registers_nothing(tmp_path, state):
    seen = register.archives(LAW)["state"]
    assert seen.endswith("-1-1")
    (tmp_path / store.FILE).unlink()
    refused("lost", add, seen, **OTHER)
    assert store.read(tmp_path) is None
    assert add("0", **OTHER)["started"]
    assert store.read(tmp_path)["archives"] == []


def test_a_stale_revision_is_refused_and_an_access_only_change_is_not(tmp_path, monkeypatch):
    first = started(tmp_path, monkeypatch)
    seen = add(first)["state"]
    refused("stale", add, first, **OTHER)
    data = store.read(tmp_path)
    data["access_revision"] += 1
    (tmp_path / store.FILE).write_bytes(checked_bytes(data))
    result = update(seen, holds="Other papers")
    assert result["state"] == f"{data['generation']}-2-0"
    assert store.read(tmp_path)["access_revision"] == 2


@pytest.mark.parametrize("word", ["7", "k3f9-7", 7, "K3F9-7-3", " K3F9-7-3 "])
def test_malformed_states_are_refused_as_bad_state(state, word):
    assert "archives" in refused("bad_state", add, word)


def test_state_with_outer_spaces_is_accepted(tmp_path, state):
    data = dict(store.read(tmp_path), generation="k3f9")
    (tmp_path / store.FILE).write_bytes(checked_bytes(data))
    assert update(" k3f9-1-1 ", place="Moved")["state"] == "k3f9-2-1"


def test_a_reused_name_is_refused_also_in_another_case_and_for_a_retired_entry(state):
    for status in ("active", "retired"):
        state = update(state, status=status)["state"]
        for name in (NAME, NAME.upper() + " "):
            refused("name_taken", add, state, root_id="root-2", prefix="ot", name=name)


def test_a_reused_prefix_is_refused_among_active_and_allowed_once_the_other_is_retired(tmp_path, state):
    other = dict(OTHER, prefix="th")
    assert refused("prefix_taken", add, state, **other) == "An active archive already has that prefix, so choose another."
    retired = update(state, status="retired")
    assert add(retired["state"], **other)["added"]
    data = store.read(tmp_path)
    assert data["agents"][0]["archives"] == [NAME, "Other"]
    assert data["access_revision"] == 2


def test_a_retired_archive_cannot_come_back_while_its_prefix_is_taken(state):
    retired = update(state, status="retired")
    other = add(retired["state"], **dict(OTHER, prefix="th"))
    # Its own prefix cannot change, so "choose another" would send the agent into a second refusal.
    assert refused("prefix_taken", update, other["state"], status="active") == (
        "An active archive already has that prefix, so this archive stays retired until that one is retired.")


def test_an_update_changes_only_the_fields_it_is_given(tmp_path, state):
    before = store.read(tmp_path)
    result = update(state, place="Moved")
    after = store.read(tmp_path)
    assert result["changed"] == ["place"] and not result["added"] and not result["started"]
    assert result["archive"] == dict(before["archives"][0], place="Moved")
    assert after["archives"] == [result["archive"]]
    assert after["revision"] == before["revision"] + 1
    assert after["agents"] == before["agents"] and after["access_revision"] == 1
    assert len(after["changes"]) == 2 and "place" in after["changes"][-1]["what"]


def test_an_update_with_nothing_new_writes_nothing(tmp_path, state, monkeypatch):
    before = store.read(tmp_path)
    monkeypatch.setattr(store, "write", lambda *args: pytest.fail("unexpected write"))
    result = add(state, name=" test holding bv ")
    assert result["changed"] == [] and result["state"] == state
    assert result["archive"]["name"] == NAME and store.read(tmp_path) == before


@pytest.mark.parametrize("fields", [dict(name="Other"), dict(prefix="ot")])
def test_an_update_with_another_name_or_prefix_is_refused(state, fields):
    refused("fixed", update, state, **fields)


@pytest.mark.parametrize("fields", [dict(keeper_role=FINANCE), dict(keeper_name="Alex")])
def test_a_second_keeper_for_a_registered_folder_is_refused(state, fields):
    assert "change_keeper" in refused("keeper_fixed", update, state, **fields)


@pytest.mark.parametrize("fields", [
    dict(name="a"*61), dict(name="all"), dict(name=" ALL "), dict(keeper_name="a"*41),
    dict(keeper_role="a"*61), dict(as_role="a"*61), dict(prefix="TH"), dict(prefix="1a"),
    dict(prefix="abcdefghi"), dict(storage="dropbox"), dict(root_id=" "), dict(as_role=""),
])
def test_over_long_names_and_bad_prefixes_and_other_storage_are_refused(tmp_path, monkeypatch, fields):
    refused("invalid", add, started(tmp_path, monkeypatch), **fields)


@pytest.mark.parametrize("role", ["", " ", "a"*61])
def test_archives_refuses_invalid_roles(state, role):
    refused("invalid", register.archives, role)


def test_a_status_other_than_active_or_retired_is_refused_on_addition_and_update(tmp_path, monkeypatch):
    first = started(tmp_path, monkeypatch)
    refused("invalid", add, first, status="inactive")
    assert store.read(tmp_path)["revision"] == 0
    refused("invalid", update, add(first)["state"], status="inactive", place="Moved")
    assert store.read(tmp_path)["revision"] == 1


def test_an_addition_names_what_is_missing(tmp_path, monkeypatch):
    message = refused("invalid", update, started(tmp_path, monkeypatch))
    for field in ("name", "place", "prefix", "holds", "keeper_role", "keeper_name"):
        assert field in message


def test_unknown_keys_survive_an_update(tmp_path, state):
    data = dict(store.read(tmp_path), later={"東京": [{"é": "café"}]})
    data["archives"][0]["extra"] = [1]
    (tmp_path / store.FILE).write_bytes(checked_bytes(data))
    update(state, place="Moved")
    data = store.read(tmp_path)
    assert data["later"] == {"東京": [{"é": "café"}]} and data["archives"][0]["extra"] == [1]


def test_archives_marks_keeper_reader_and_not_yours(tmp_path, state):
    data = store.read(tmp_path)
    sam = register.archives(LAW)
    assert sam["register"] == "ok" and sam["agents"] == data["agents"]
    assert sam["you"] == dict(role=LAW, known=True, archives=[NAME], answered=False)
    assert sam["next"] == [register.HAND_ON]
    entry = data["archives"][0]
    assert sam["archives"] == [dict({k: v for k, v in entry.items() if k not in ("added", "keeper_since")},
                                   keeper="Sam (specialist:law)", yours="keeper")]
    alex = dict(role=FINANCE, name="Alex", set="2026-12-21")
    data["agents"].append(alex)
    for access, yours in [([], "not yours"), ("all", "reader"), ([NAME], "reader")]:
        alex["archives"] = access
        (tmp_path / store.FILE).write_bytes(checked_bytes(data))
        result = register.archives(FINANCE)
        assert result["archives"][0]["yours"] == yours
        assert result["you"] == dict(role=FINANCE, known=True, archives=access, answered=True)
        assert result["next"] == [register.HAND_ON]
    assert add(state, **OTHER, keeper_role=FINANCE, keeper_name="Alex")["added"]
    assert store.read(tmp_path)["agents"][-1]["archives"] == [NAME, "Other"]


def test_a_keeper_with_all_needs_no_access_change(tmp_path, state):
    data = store.read(tmp_path)
    data["agents"][0].update(archives="all", set="2026-12-21")
    (tmp_path / store.FILE).write_bytes(checked_bytes(data))
    add(state, **OTHER)
    after = store.read(tmp_path)
    assert after["agents"] == data["agents"] and after["access_revision"] == 1


def test_a_caller_not_in_the_register_gets_the_two_questions_and_may_read(state):
    result = register.archives(CALLER)
    assert result["you"] == dict(role=CALLER, known=False, archives=None, answered=False)
    assert result["archives"][0]["yours"] == "reader"
    assert result["next"] == [
        "Ask the operator whether you get all archives or only some.",
        "Ask whether you are to keep any of them.",
        "Record the answers with `set_access`.",
        register.HAND_ON,
    ]


def test_a_keeper_never_asked_still_gets_the_access_question(state):
    add(state, **OTHER, keeper_role=FINANCE, keeper_name="Alex")
    result = register.archives(LAW)
    assert [a["yours"] for a in result["archives"]] == ["keeper", "reader"]
    assert result["next"] == [
        "File in the archives you keep.",
        "Ask the operator whether you get all the other archives or only some.",
        "Record the answer with `set_access`.",
        register.HAND_ON,
    ]


def test_no_question_while_no_archive_is_registered(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    for state in ("0", "started"):
        if state == "started":
            add("0")
        steps = " ".join(register.archives(LAW)["next"][:-1]).lower()
        assert "?" not in steps and "set_access" not in steps and "access" not in steps
        assert all(word in steps for word in ("read", "file nothing", "operator", "guide", "propos"))


def test_the_hand_on_sentence_ends_next_under_every_register_condition(tmp_path, monkeypatch):
    def check(condition):
        result = register.archives(CALLER)
        assert result["register"] == condition and result["next"][-1] == register.HAND_ON

    assert all(word in register.HAND_ON for word in ("archive", "cannot load skills", "does not read or file", "hands"))
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA", raising=False)
    check("none")
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    check("empty")
    first = add("0")
    check("empty")
    add(first["state"])
    check("ok")
    (tmp_path / store.FILE).write_bytes(b"{")
    check("unreadable")
    (tmp_path / store.FILE).write_text('{"register": 2}')
    check("newer")


@pytest.mark.parametrize("role", ["Sam", "sAM"])
def test_a_name_passed_as_role_is_pointed_out(state, role):
    hint, *steps = register.archives(role)["next"]
    assert "role" in hint and "platform" in hint and "name you go by" in hint
    assert steps == register.archives(CALLER)["next"]


def test_an_unreadable_register_refuses_register_archive_and_says_so_on_read(tmp_path, state):
    (tmp_path / store.FILE).write_bytes(b"{")
    result = register.archives(LAW)
    assert result["register"] == "unreadable" and "state" not in result
    steps = " ".join(result["next"][:-1]).lower()
    assert all(word in steps for word in ("cannot be read", "guide", "file nothing", "register nothing",
                                           "operator", "try again later"))
    refused("unreadable", add, state)


def test_a_newer_register_lists_archives_and_refuses_register_archive(tmp_path, state):
    data = dict(store.read(tmp_path), register=2)
    (tmp_path / store.FILE).write_bytes(checked_bytes(data))
    result = register.archives(LAW)
    assert result["register"] == "newer" and result["state"] == store.state_of(data)
    assert result["archives"][0]["name"] == NAME
    assert "updated" in result["next"][0] and "nothing" in result["next"][0]
    refused("newer", add, state)


def test_every_refusal_is_one_sentence(tmp_path, state, monkeypatch):
    for kind, word, fields in [
        ("bad_state", 7, {}), ("stale", "0", {}), ("invalid", state, dict(status="inactive")),
        ("fixed", state, dict(prefix="ot")), ("keeper_fixed", state, dict(keeper_name="Alex")),
        ("name_taken", state, dict(root_id="root-2", prefix="ot")),
        ("prefix_taken", state, dict(root_id="root-2", name="Other")),
    ]:
        refused(kind, add, word, **fields)
    with monkeypatch.context() as patch:
        patch.setattr(store, "LOCK_WAIT", 0)
        def busy(*args):
            raise BlockingIOError()
        patch.setattr(store.fcntl, "flock", busy)
        refused("busy", add, state)
    with monkeypatch.context() as patch:
        def cannot_write(*args):
            raise OSError("disk")
        patch.setattr(store.os, "replace", cannot_write)
        refused("cannot_write", add, state, **OTHER)
    path = tmp_path / store.FILE
    path.write_text('{"register": 2}')
    refused("newer", add, state)
    path.write_bytes(b"")
    refused("unreadable", add, state)
    path.unlink()
    refused("lost", add, state)
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA")
    refused("no_register", add, state)


def test_many_processes_registering_at_once_lose_nothing(tmp_path, monkeypatch):
    started(tmp_path, monkeypatch)
    script = r"""
import os, sys, time
from pathlib import Path
import register
import register_store as store
folder = Path(os.environ["CLAUDE_PLUGIN_DATA"])
i = int(sys.argv[1])
(folder / f"ready-{i}").touch()
deadline = time.monotonic() + 15
while len(list(folder.glob("ready-*"))) < 8:
    if time.monotonic() > deadline:
        raise RuntimeError("workers did not start")
    time.sleep(0.01)
original_read = store.read
first = True
def slow_read(path):
    global first
    data = original_read(path)
    if first:
        first = False
        time.sleep(0.3)
    return data
for j in range(5):
    while True:
        state = register.archives(f"keeper:{i}")["state"]
        store.read = slow_read
        try:
            register.register_archive(name=f"Archive {i}-{j}", storage="drive",
                root_id=f"root-{i}-{j}", place="Test", prefix=f"a{i}{j}", holds="Papers",
                keeper_role=f"keeper:{i}", keeper_name="Sam", as_role="resident:assistant", state=state)
            break
        except store.RegisterError as error:
            if error.kind != "stale":
                raise
        finally:
            store.read = original_read
"""
    env = {**os.environ, "PYTHONPATH": str(Path(register.__file__).parent)}
    children = [subprocess.Popen([sys.executable, "-c", script, str(i)], env=env)
                for i in range(8)]
    try:
        for child in children:
            assert child.wait(timeout=30) == 0
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait()
    data = store.read(tmp_path)
    assert len(data["archives"]) == 40
    assert len({a["name"] for a in data["archives"]}) == 40
    assert len({a["prefix"] for a in data["archives"]}) == 40
    assert data["revision"] == 40
    assert sorted(a["role"] for a in data["agents"]) == [f"keeper:{i}" for i in range(8)]


@pytest.mark.parametrize("field", ["place", "holds", "added", "keeper_since"])
def test_missing_archive_field_is_unreadable_even_with_valid_check(tmp_path, state, field):
    data = store.read(tmp_path)
    del data["archives"][0][field]
    path = tmp_path / store.FILE
    raw = checked_bytes(data)
    path.write_bytes(raw)
    assert register.archives(LAW)["register"] == "unreadable"
    assert path.read_bytes() == raw
    refused("unreadable", update, state, place="Moved", holds="Papers")


@pytest.mark.parametrize("field", ["place", "holds"])
def test_updates_cannot_write_non_text(state, field):
    refused("invalid", update, state, **{field: 1})


def test_newer_register_does_not_apply_version_one_rules(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    (tmp_path / store.FILE).write_text('{"register":2,"archives":[null]}')
    assert register.archives(LAW)["register"] == "newer"
