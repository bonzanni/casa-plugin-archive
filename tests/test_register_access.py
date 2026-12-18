"""Access answers and approved changes of keeper under the register lock."""
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

import register
import register_store as store
from register_fixtures import START_WORDS, WORDS, add, checked_bytes, started

LAW = "specialist:law"
FINANCE = "specialist:finance"
CALLER = "resident:assistant"
NAME = "Test Holding BV"
OTHER = dict(name="Other", root_id="root-2", prefix="ot", place="Administration/Other")
THIRD = dict(name="Third", root_id="root-3", prefix="td", place="Administration/Third")


def look():
    return register.archives(CALLER)["state"]


@pytest.fixture
def state(tmp_path, monkeypatch):
    add(started(tmp_path, monkeypatch))
    return look()


def access(state, role=FINANCE, name="Alex", as_role=CALLER, **fields):
    return register.set_access(role=role, name=name, as_role=as_role, state=state, **fields)


def change(state, archive=NAME, role=FINANCE, name="Alex"):
    return register.change_keeper(role, name, archive, state)


def sentence(message):
    assert message[0].isupper() and message.endswith(".") and message.count(".") == 1
    assert "\n" not in message and "Traceback" not in message
    return message


def refused(kind, call, *args, **kwargs):
    folder = store.folder()
    path = folder / store.FILE if folder else None
    before = path.read_bytes() if path and path.exists() else None
    with pytest.raises(store.RegisterError) as error:
        call(*args, **kwargs)
    assert error.value.kind == kind
    assert WORDS[kind] in error.value.message
    assert (path.read_bytes() if path and path.exists() else None) == before
    return sentence(error.value.message)


def test_set_access_records_all_and_the_set_date(state, tmp_path, monkeypatch):
    monkeypatch.setattr(register, "today", lambda: "2026-12-22")
    result = access(state, give=["all"])
    data = store.read(tmp_path)
    assert result["started"] is False
    sentence(result["note"])
    assert result["agent"] == data["agents"][-1] == {
        "role": FINANCE, "name": "Alex", "archives": "all", "set": "2026-12-22"}
    assert result["state"] == look() == f"{data['generation']}-1-2"
    assert len(data["changes"]) == 2
    event = data["changes"][-1]
    assert event["by"] == CALLER and event["on"] == "2026-12-22" and FINANCE in event["what"]
    assert access(look(), give=[NAME])["agent"]["archives"] == "all"


def test_set_access_gives_and_takes_named_archives(state):
    add(state, **OTHER)
    add(look(), **THIRD)
    first = access(look(), give=[NAME, "Other"])
    result = access(first["state"], give=[NAME, "Other", "Third"], take=[" other "], name="Sam")
    assert result["agent"]["archives"] == [NAME, "Third"]
    assert result["agent"]["name"] == "Sam"
    assert register.archives(FINANCE)["you"]["archives"] == [NAME, "Third"]


def test_a_name_in_another_case_or_with_outer_spaces_is_matched(state):
    assert access(state, give=["test holding bv "])["agent"]["archives"] == [NAME]
    assert change(look(), " TEST holding BV")["changed"] == [NAME]


@pytest.mark.parametrize("word", ["all", "All", " ALL "])
def test_all_mixed_with_names_is_refused(state, word):
    assert "give" in refused("invalid", access, state, give=[word, NAME])


@pytest.mark.parametrize("word", ["All", " ALL "])
def test_all_matches_with_case_and_outer_spaces(state, word):
    assert access(state, give=[word])["agent"]["archives"] == "all"


@pytest.mark.parametrize("word", ["All", " all "])
def test_change_keeper_all_matches_with_case_and_outer_spaces(state, word):
    assert change(state, word)["changed"] == [NAME]


def test_taking_from_all_leaves_every_other_registered_archive_retired_included(state):
    add(state, **OTHER)
    add(look(), **THIRD, status="retired")
    access(look(), give=["all"])
    assert access(look(), take=[NAME])["agent"]["archives"] == ["Other", "Third"]


def test_taking_from_all_with_a_retired_archive_the_role_keeps_keeps_it(state):
    add(state, **OTHER, status="retired", keeper_role=FINANCE, keeper_name="Alex")
    access(look(), give=["all"])
    assert access(look(), take=[NAME])["agent"]["archives"] == ["Other"]


@pytest.mark.parametrize("status", ["active", "retired"])
def test_taking_an_archive_the_role_keeps_is_refused(state, status):
    add(state, status=status)
    message = refused("keeps", access, look(), role=LAW, name="Sam", take=[NAME])
    assert NAME in message and "change_keeper" in message


@pytest.mark.parametrize("field", ["give", "take"])
def test_an_unknown_name_is_refused(state, field):
    access(state, give=["all"])
    message = refused("unknown_archive", access, look(), **{field: [NAME, "Other", "Third"]})
    assert "Other" in message and "Third" not in message


def test_set_access_with_neither_give_nor_take_records_the_answer_only(state, tmp_path):
    result = access(state, role=LAW, name="Sam")
    assert result["agent"]["archives"] == [NAME]
    assert result["agent"]["set"] == register.today()
    assert register.archives(LAW)["you"]["answered"] is True
    assert result["state"] == f"{store.read(tmp_path)['generation']}-1-2"
    assert access(look())["agent"]["archives"] == []


def test_a_stale_access_revision_refuses_set_access(state):
    access(state, give=[NAME])
    refused("stale", access, state, take=[NAME])
    assert access(look(), take=[NAME])["agent"]["archives"] == []


def test_set_access_after_an_archive_write_needs_a_fresh_look(state):
    generation = state.split("-")[0]
    assert state == f"{generation}-1-1"
    access(state, give=[NAME], as_role=FINANCE)
    assert look() == f"{generation}-1-2"
    moved = register.register_archive(storage="drive", root_id="root-1", place="Moved",
                                      as_role=CALLER, state=state)
    assert moved["changed"] == ["place"]
    assert moved["state"] == f"{generation}-2-1"
    refused("stale", access, moved["state"], take=[NAME])
    assert access(look(), take=[NAME])["agent"]["archives"] == []


@pytest.mark.parametrize("call", [access, change])
def test_a_write_on_0_with_no_file_starts_the_register_for_set_access_and_change_keeper(
        tmp_path, monkeypatch, call):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    result = call("0")
    assert result["started"] is True
    if call is access:
        assert result["agent"] is None
    else:
        assert result["changed"] == [] and result["first"] is None
    assert START_WORDS in sentence(result["note"])
    data = store.read(tmp_path)
    assert data == dict(store.new_register(), generation=data["generation"])
    assert result["state"] == look() == f"{data['generation']}-0-0"
    refused("stale", call, "0")


@pytest.mark.parametrize("call", [access, change])
@pytest.mark.parametrize("raw,kind", [(b"", "unreadable"), (b'{"register":2}', "newer")])
def test_an_unreadable_or_newer_register_refuses_set_access_and_change_keeper(
        state, tmp_path, call, raw, kind):
    (tmp_path / store.FILE).write_bytes(raw)
    refused(kind, call, state)


def test_change_keeper_changes_one_archive_and_adds_the_agent(state, tmp_path, monkeypatch):
    before = store.read(tmp_path)
    monkeypatch.setattr(register, "today", lambda: "2026-12-22")
    result = change(state)
    data = store.read(tmp_path)
    assert result["started"] is False and result["changed"] == [NAME]
    sentence(result["note"])
    assert result["state"] == f"{data['generation']}-2-1"
    assert look() == f"{data['generation']}-2-2"
    assert data["archives"] == [dict(before["archives"][0], keeper_role=FINANCE,
                                     keeper_name="Alex", keeper_since="2026-12-22")]
    assert data["agents"] == [*before["agents"], dict(role=FINANCE, name="Alex", archives=[NAME])]
    assert len(data["changes"]) == 2
    event = data["changes"][-1]
    assert event["by"] == "operator approval" and event["on"] == "2026-12-22"
    assert all(word in event["what"] for word in (NAME, LAW, FINANCE))


def test_change_keeper_all_skips_what_the_role_already_keeps(state, tmp_path):
    add(state, **OTHER, keeper_role=FINANCE, keeper_name="Alex")
    add(look(), **THIRD)
    before = store.read(tmp_path)
    seen = look()
    with patch.object(store, "write", wraps=store.write) as write:
        result = change(seen, "all")
        write.assert_called_once()
    data = store.read(tmp_path)
    assert result["changed"] == [NAME, "Third"]
    assert data["archives"][1] == before["archives"][1]
    assert all(a["keeper_role"] == FINANCE for a in data["archives"])
    assert data["revision"] == before["revision"] + 1
    assert data["access_revision"] == before["access_revision"] + 1
    assert data["agents"][-1]["archives"] == ["Other", NAME, "Third"]
    events = data["changes"][len(before["changes"]):]
    assert len(events) == 2
    for event, name in zip(events, result["changed"]):
        assert event["by"] == "operator approval" and name in event["what"]


def test_change_keeper_all_with_nothing_left_is_refused(state):
    refused("nothing_to_change", change, state, "all", LAW, "Sam")


def test_change_keeper_to_the_same_role_is_nothing_to_change(state):
    refused("nothing_to_change", change, state, role=LAW, name="Alex")


def test_change_keeper_on_an_unknown_archive_is_refused(state):
    assert "other" in refused("unknown_archive", change, state, "other")


def test_change_keeper_on_a_stale_revision_is_refused(state):
    add(state, place="Moved")
    message = refused("stale", change, state)
    assert "archives" in message and "ask again" in message


def test_an_approved_change_keeper_still_runs_after_an_access_change(state, tmp_path):
    generation = state.split("-")[0]
    assert state == f"{generation}-1-1"
    answer = access(state, give=["all"], as_role=FINANCE)["agent"]
    assert look() == f"{generation}-1-2"
    result = change(state)
    assert result["changed"] == [NAME] and result["state"] == f"{generation}-2-1"
    assert look() == f"{generation}-2-2"
    assert answer in store.read(tmp_path)["agents"]
    refused("stale", access, result["state"], role=LAW, name="Sam", take=[NAME])
    assert answer in store.read(tmp_path)["agents"]
    assert access(look(), role=LAW, name="Sam", take=[NAME])["agent"]["archives"] == []


def test_change_keeper_on_a_state_from_a_lost_register_is_refused(state, tmp_path, monkeypatch):
    (tmp_path / store.FILE).unlink()
    refused("lost", change, state)
    generation = "k3f9" if not state.startswith("k3f9") else "a123"
    with patch.object(store, "new_register", return_value=dict(store.new_register(), generation=generation)):
        add(started(tmp_path, monkeypatch))
    assert look() == f"{generation}-1-1" and state.endswith("-1-1")
    refused("stale", change, state)


def test_the_old_keeper_is_a_reader_afterwards_and_archives_says_so(state):
    access(state, role=LAW, name="Sam")
    change(look())
    assert register.archives(LAW)["archives"][0]["yours"] == "reader"
    assert register.archives(FINANCE)["archives"][0]["yours"] == "keeper"


def test_change_keeper_tells_the_new_keeper_what_to_do_first(state):
    first = sentence(change(state)["first"])
    assert first == (
        "In each archive, run the tidy-up listing without rebuilding any index and finish "
        "what it lists before your first filing, then run the whole tidy-up including the "
        "rebuild at the start of your next session there.")


def test_change_keeper_tells_the_caller_to_hand_the_change_to_the_new_keeper(state):
    # Live acceptance on casa-test: the caller asked the operator whether to tell the new keeper, and after
    # `all` told nobody; the answer now says it, and that the new keeper takes over every archive changed.
    result = change(state)
    assert sentence(result["next"]) == (
        f"If you are not {FINANCE}, tell Alex now that it keeps every archive in `changed` and pass `first` on "
        f"to it; if you are, do `first` in every one of them yourself.")


def test_a_retired_archive_changes_keeper_by_name_and_not_by_all(state, tmp_path):
    add(state, **OTHER, status="retired")
    assert change(look(), "all")["changed"] == [NAME]
    assert store.read(tmp_path)["archives"][1]["keeper_role"] == LAW
    assert change(look(), "Other")["changed"] == ["Other"]
    retired = store.read(tmp_path)["archives"][1]
    assert retired["status"] == "retired" and retired["keeper_role"] == FINANCE


@pytest.mark.parametrize("call", [access, change])
def test_opening_checks(state, monkeypatch, call):
    refused("bad_state", call, "7")
    refused("invalid", call, state, role="r" * 61)
    refused("invalid", call, state, name="a" * 41)
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA")
    refused("no_register", call, state)


def test_access_argument_limits_and_lists(state):
    refused("invalid", access, state, as_role="r" * 61)
    refused("invalid", access, state, give=NAME)
    refused("invalid", access, state, take=[1])


def test_many_processes_changing_access_and_keepers_at_once_lose_nothing(tmp_path, monkeypatch):
    add(started(tmp_path, monkeypatch))
    for i in range(1, 4):
        add(look(), name=f"Archive {i}", root_id=f"root-{i + 1}", prefix=f"a{i}")
    before = store.read(tmp_path)
    script = r"""
import os, sys, time
from pathlib import Path
import register
import register_store as store
folder = Path(os.environ["CLAUDE_PLUGIN_DATA"])
i = int(sys.argv[1])
(folder / f"ready-{i}").touch()
deadline = time.monotonic() + 20
while len(list(folder.glob("ready-*"))) < 16:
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
        time.sleep(0.5)
    return data
while True:
    state = register.archives(f"worker:{i}")["state"]
    store.read = slow_read
    try:
        if i < 12:
            register.set_access(role=f"reader:{i}", name="Alex", give=["all"],
                                as_role="resident:assistant", state=state)
        else:
            archive = "Test Holding BV" if i == 12 else f"Archive {i - 12}"
            register.change_keeper(f"keeper:{i}", "Sam", archive, state)
        break
    except store.RegisterError as error:
        if error.kind not in ("stale", "busy"):
            raise
    finally:
        store.read = original_read
"""
    env = {**os.environ, "PYTHONPATH": str(Path(register.__file__).parent)}
    children = [subprocess.Popen([sys.executable, "-c", script, str(i)], env=env)
                for i in range(16)]
    try:
        for child in children:
            assert child.wait(timeout=45) == 0
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait()
    data = store.read(tmp_path)
    readers = [a for a in data["agents"] if a["role"].startswith("reader:")]
    assert {a["role"] for a in readers} == {f"reader:{i}" for i in range(12)}
    assert all(a.get("set") for a in readers)
    assert {a["name"]: a["keeper_role"] for a in data["archives"]} == {
        "Test Holding BV": "keeper:12", **{f"Archive {i}": f"keeper:{i + 12}" for i in range(1, 4)}}
    assert data["revision"] == before["revision"] + 4
    assert not list(tmp_path.glob("*.tmp"))


def test_every_write_produces_a_readable_register(tmp_path, monkeypatch):
    def checked():
        path = tmp_path / store.FILE
        before = path.read_bytes()
        data = store.read(tmp_path)
        assert json.loads(before) == json.loads(checked_bytes(data))
        assert path.read_bytes() == before
        return store.state_of(data)

    state = started(tmp_path, monkeypatch)
    assert checked() == state
    for i in range(8):
        state = add(state, name=f"Archive {i}", root_id=f"root-{i}", prefix=f"a{i}")["state"]
        checked()
    for fields in [dict(place="Moved", holds="Other papers"), dict(status="retired"), dict(status="active")]:
        register.register_archive(storage="drive", root_id="root-0", as_role=CALLER, state=checked(), **fields)
    access(checked(), give=["Archive 1"])
    access(checked(), give=["all"])
    access(checked(), take=["Archive 2"])
    change(checked(), "Archive 2")
    change(checked(), "all")
    for i in range(50):
        register.register_archive(storage="drive", root_id="root-0", as_role=CALLER,
                                  state=checked(), place=f"Move {i}")
        access(checked(), role="reader", give=["all"])
        change(checked(), "Archive 0", LAW, "Sam")
        change(checked(), "Archive 0")
    checked()


@pytest.mark.skipif(os.geteuid() == 0, reason="root can open a directory without read permission")
def test_change_keeper_cannot_open_folder_for_sync(state, tmp_path):
    tmp_path.chmod(0o300)
    try:
        refused("cannot_write", change, state)
    finally:
        tmp_path.chmod(0o700)
    assert not list(tmp_path.glob("*.tmp"))


def test_directory_sync_failure_after_rename_still_returns_handover(state, tmp_path, monkeypatch):
    fsync = os.fsync
    synced = []

    def fail_directory(fd):
        if os.path.samestat(os.fstat(fd), tmp_path.stat()):
            synced.append(fd)
            raise OSError("directory sync failed")
        fsync(fd)

    monkeypatch.setattr(os, "fsync", fail_directory)
    assert change(state)["first"]
    assert synced and store.read(tmp_path)["archives"][0]["keeper_role"] == FINANCE


@pytest.mark.parametrize("part", ["generation", "revision"])
def test_set_access_refuses_stale_state_with_matching_access_revision(state, tmp_path, part):
    data = store.read(tmp_path)
    generation = data["generation"]
    revision = data["revision"]
    if part == "generation":
        generation = "abcd" if generation != "abcd" else "efgh"
    else:
        revision -= 1
    stale = f"{generation}-{revision}-{data['access_revision']}"
    refused("stale", access, stale, give=[NAME])


def test_change_keeper_limits_archive_before_matching(state):
    padded = NAME.ljust(61)
    assert "archive" in refused("invalid", change, state, padded)
    assert change(state, padded[:60])["changed"] == [NAME]


@pytest.fixture
def colliding_names(state, monkeypatch):
    add(state, **OTHER)
    original = store.name_key

    def fold(name):
        key = original(name)
        return original(NAME) if key == "other" else key

    monkeypatch.setattr(store, "name_key", fold)
    monkeypatch.setattr(register, "name_key", fold)
    assert register.archives(CALLER)["register"] == "ok"


@pytest.mark.parametrize("chosen,remaining", [(NAME, "Other"), ("Other", NAME)])
def test_exact_name_wins_after_unicode_change(colliding_names, chosen, remaining):
    spelling = f" {chosen} "
    assert access(look(), give=[spelling])["agent"]["archives"] == [chosen]
    assert access(look(), give=[" ALL "], take=[spelling])["agent"]["archives"] == [remaining]
    assert change(look(), spelling)["changed"] == [chosen]
    entries = register.archives(CALLER)["archives"]
    assert {a["name"]: a["keeper_role"] for a in entries} == {chosen: FINANCE, remaining: LAW}
    root = next(a["root_id"] for a in entries if a["name"] == chosen)
    result = register.register_archive(storage="drive", root_id=root, name=spelling,
                                       place="Moved", state=look(), as_role=CALLER)
    assert result["archive"]["name"] == chosen


def test_ambiguous_name_never_selects_an_archive(colliding_names):
    state = look()
    for field in ("give", "take"):
        refused("unknown_archive", access, state, **{field: ["OTHER"]})
    refused("unknown_archive", change, state, "OTHER")
    refused("unknown_archive", add, state, name="OTHER", place="Moved")
    refused("fixed", add, state, name="Other", place="Moved")
    refused("name_taken", add, state, **{**THIRD, "name": "OTHER"})
