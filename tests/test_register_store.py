"""Register storage, including contention and interrupted writes in real processes."""
import contextlib
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time

import pytest

from register_fixtures import WORDS, checked_bytes

import register_store as store


@contextlib.contextmanager
def _child(tmp_path, body):
    script = f"""
import os, signal, time
from pathlib import Path
import register_store as store
folder = Path({str(tmp_path)!r})
{body}
"""
    env = {**os.environ, "PYTHONPATH": str(Path(store.__file__).parent)}
    with subprocess.Popen([sys.executable, "-c", script], env=env, stdout=subprocess.PIPE) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                child.kill()


@contextlib.contextmanager
def _holder(tmp_path, seconds):
    with _child(tmp_path, f"""
with store.locked(folder):
    print("locked", flush=True)
    time.sleep({seconds})
""") as child:
        assert select.select([child.stdout], [], [], 5)[0]
        assert child.stdout.readline() == b"locked\n"
        yield child


def test_folder_uses_only_configured_path_and_creates_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA", raising=False)
    assert store.folder() is None
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", "")
    assert store.folder() is None
    path = tmp_path / "data" / "archive"
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(path))
    assert store.folder() == path
    assert store.read(path) is None and not path.exists()
    with store.locked(path):
        assert (path / store.LOCK).is_file()


def test_new_register_and_state(tmp_path):
    data = store.new_register()
    assert data == dict(register=1, generation=data["generation"], revision=0,
                        access_revision=0, archives=[], agents=[], changes=[])
    assert store.state_of(dict(data, revision=7, access_revision=3)) == f"{data['generation']}-7-3"


def test_no_file_reads_as_none_and_state_0(tmp_path):
    assert store.read(tmp_path) is None and store.state_of(None) == "0"
    assert list(tmp_path.iterdir()) == []


def _invalid_fields():
    valid = dict(store.new_register(), generation="k3f9")
    for field, wrong in dict(generation=7, revision=True, access_revision=False,
                             archives={}, agents="all", changes=None).items():
        missing = valid.copy()
        del missing[field]
        yield pytest.param(checked_bytes(missing), id=f"missing-{field}")
        yield pytest.param(checked_bytes({**valid, field: wrong}), id=f"wrong-{field}")


@pytest.mark.parametrize("content", [
    *_invalid_fields(),
    b"", b"[]", b'{"register": true}', b"{", b'{"archives": []}', b'{"register": "1"}', b"\xff\xfe",
])
def test_a_file_that_is_not_a_register_is_unreadable_not_empty(tmp_path, content):
    (tmp_path / store.FILE).write_bytes(content)
    with pytest.raises(store.RegisterError) as e:
        store.read(tmp_path)
    assert WORDS["unreadable"] in e.value.message
    assert e.value.kind == "unreadable"
    assert (tmp_path / store.FILE).read_bytes() == content


def test_write_then_read_round_trips_and_keeps_unknown_keys(tmp_path):
    data = store.new_register()
    data["later"] = {"é": [{"東京": "café"}]}
    data["revision"] = 1
    data["archives"].append(dict(name="A", place="A", holds="Papers", added="2026-12-21",
                                 keeper_since="2026-12-21", new_field=7, storage="drive", root_id="a", prefix="a",
                                 keeper_role="r", keeper_name="Sam", status="active"))
    data["agents"].append(dict(role="r", name="Sam", archives=["A"], extra=True))
    with store.locked(tmp_path):
        store.write(tmp_path, data)
    assert store.read(tmp_path) == data
    assert sorted(p.name for p in tmp_path.iterdir()) == [store.FILE, store.LOCK]


def test_checksum_is_canonical_across_processes(tmp_path):
    data = dict(store.new_register(), later={"é": [{"東京": "café"}]})
    with store.locked(tmp_path):
        store.write(tmp_path, data)
    expected = json.loads(checked_bytes(data))
    assert json.loads((tmp_path / store.FILE).read_bytes()) == expected
    with _child(tmp_path, f"""
with store.locked(folder):
    store.write(folder, {dict(reversed(data.items()))!r})
""") as child:
        assert child.wait(timeout=5) == 0
    assert json.loads((tmp_path / store.FILE).read_bytes()) == expected


def test_generation_is_four_chars_and_differs(tmp_path):
    gens = {store.new_register()["generation"] for _ in range(20)}
    assert len(gens) > 1 and all(re.fullmatch(r"[a-z0-9]{4}", g) for g in gens)


@pytest.mark.parametrize("word, parsed", [
    ("0", None), ("k3f9-7-3", ("k3f9", 7, 3)), (" k3f9-7-3 ", ("k3f9", 7, 3)),
])
def test_parse_state(word, parsed):
    assert store.parse_state(word) == parsed


@pytest.mark.parametrize("word", [
    "", "7", "k3f9-7", "k3f9-7-3-1", "K3F9-7-3", "k3f9-a-3", 7, 0, 1.5, None, "k3f9--7-3",
])
def test_a_malformed_state_is_refused(word):
    with pytest.raises(store.RegisterError) as e:
        store.parse_state(word)
    assert WORDS["bad_state"] in e.value.message
    assert e.value.kind == "bad_state"


def test_a_newer_register_is_read_and_never_written(tmp_path):
    newer = dict(store.new_register(), register=2, shape="unknown")
    (tmp_path / store.FILE).write_text(json.dumps(newer))
    assert store.read(tmp_path)["register"] == 2
    with store.locked(tmp_path), pytest.raises(store.RegisterError) as e:
        store.write(tmp_path, newer)
    assert WORDS["newer"] in e.value.message
    assert e.value.kind == "newer" and json.loads((tmp_path / store.FILE).read_text()) == newer


def test_a_write_that_fails_leaves_the_old_file_whole_and_no_temp(tmp_path, monkeypatch):
    first = store.new_register()
    with store.locked(tmp_path):
        store.write(tmp_path, first)
    monkeypatch.setattr(os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    with store.locked(tmp_path), pytest.raises(store.RegisterError) as e:
        store.write(tmp_path, dict(first, revision=9))
    assert WORDS["cannot_write"] in e.value.message
    assert e.value.kind == "cannot_write" and store.read(tmp_path) == first
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]


def test_a_folder_that_cannot_be_written_refuses_in_one_sentence(tmp_path):
    first = store.new_register()
    with store.locked(tmp_path):
        store.write(tmp_path, first)
    tmp_path.chmod(0o500)
    try:
        with pytest.raises(store.RegisterError) as e:
            with store.locked(tmp_path):
                store.write(tmp_path, dict(first, revision=1))
        assert WORDS[e.value.kind] in e.value.message
        assert e.value.kind in ("cannot_write", "busy") and "\n" not in e.value.message
    finally:
        tmp_path.chmod(0o700)
    assert store.read(tmp_path) == first
    assert not list(tmp_path.glob("*.tmp"))
    assert e.value.message.endswith(".") and e.value.message.count(".") == 1


@pytest.mark.parametrize("moment", [
    "before the rename", "after the rename",
])
def test_a_writer_killed_in_the_middle_of_a_write_leaves_a_whole_file(tmp_path, moment):
    first = store.new_register()
    with store.locked(tmp_path):
        store.write(tmp_path, first)
    second = dict(first, access_revision=1)
    with _child(tmp_path, f"""
replace = os.replace
def interrupt(src, dst):
    if {moment!r} == "after the rename":
        replace(src, dst)
    os.kill(os.getpid(), signal.SIGKILL)

os.replace = interrupt
with store.locked(folder):
    store.write(folder, {second!r})
""") as child:
        assert child.wait(timeout=5) == -signal.SIGKILL
    assert store.read(tmp_path) == (first if moment == "before the rename" else second)
    third = dict(first, access_revision=2)
    start = time.monotonic()
    with store.locked(tmp_path):
        store.write(tmp_path, third)
    assert time.monotonic() - start < 1
    assert store.read(tmp_path) == third


def test_changes_are_trimmed_to_the_newest_50(tmp_path):
    data = store.new_register()
    data["changes"] = [{"on": "2026-01-01", "what": str(i), "by": "r"} for i in range(60)]
    with store.locked(tmp_path):
        store.write(tmp_path, data)
    kept = store.read(tmp_path)["changes"]
    assert len(kept) == 50 and kept[-1]["what"] == "59" and kept[0]["what"] == "10"


def test_a_second_writer_waits_and_then_is_refused_as_busy(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "LOCK_WAIT", 0.3)
    with _holder(tmp_path, 2) as child:
        start = time.monotonic()
        with pytest.raises(store.RegisterError) as e:
            with store.locked(tmp_path):
                pytest.fail("entered a held lock")
        assert WORDS["busy"] in e.value.message
        assert e.value.kind == "busy"
        assert 0.3 <= time.monotonic() - start < 2
        assert child.wait(timeout=3) == 0


def test_the_lock_dies_with_its_holder(tmp_path):
    with _holder(tmp_path, 30) as child:
        child.kill()
        assert child.wait(timeout=5) == -signal.SIGKILL
    start = time.monotonic()
    with store.locked(tmp_path):
        assert time.monotonic() - start < 1


def test_many_processes_adding_at_once_lose_nothing(tmp_path):
    script = """
for j in range(10):
    with store.locked(folder):
        data = store.read(folder) or store.new_register()
        name = f"{i}-{j}"
        data["revision"] += 1
        data["archives"].append(dict(name=name, place=name, holds="Papers", added="2026-12-21",
                                     keeper_since="2026-12-21", storage="drive", root_id=name, prefix=f"a{i}x{j}",
                                     keeper_role=name, keeper_name="Sam", status="active"))
        data["agents"].append(dict(role=name, name="Sam", archives=[name]))
        store.write(folder, data)
"""
    with contextlib.ExitStack() as stack:
        children = [stack.enter_context(_child(tmp_path, f"i = {i}\n" + script))
                    for i in range(12)]
        for child in children:
            assert child.wait(timeout=20) == 0
    names = [entry["name"] for entry in store.read(tmp_path)["archives"]]
    assert len(names) == 120
    assert set(names) == {f"{i}-{j}" for i in range(12) for j in range(10)}


def test_unknown_numbers_and_non_bmp_text_read_in_another_process(tmp_path):
    data = dict(store.new_register(), later={"🔑": [{"numbers": [0.1, -0.0, 1e-7, 2**80]}]})
    with store.locked(tmp_path):
        store.write(tmp_path, data)
    with _child(tmp_path, f"assert store.read(folder) == {data!r}") as child:
        assert child.wait(timeout=5) == 0
