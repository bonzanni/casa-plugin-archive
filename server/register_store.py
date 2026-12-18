"""Storage and state words for the register of archives."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import string
import time

FILE = "register.json"
LOCK = "register.lock"
KNOWN = 1
KEEP_CHANGES = 50
LOCK_WAIT = 10.0

ARCHIVE_NAME_MAX = 60
ROLE_MAX = 60
AGENT_NAME_MAX = 40
STORAGE = "drive"
STATUSES = ("active", "retired")
STATE = re.compile(r"([a-z0-9]{4})-([0-9]+)-([0-9]+)")
PREFIX = re.compile(r"[a-z][a-z0-9]{0,7}")

_CANNOT_WRITE = "The register could not be written, so tell the operator and try again later."
_UNREADABLE = "The register cannot be read, so tell the operator and try again later."


class RegisterError(Exception):
    kind: str
    message: str

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


def folder() -> Path | None:
    path = os.environ.get("CLAUDE_PLUGIN_DATA")
    return Path(path) if path else None


def name_key(name: str) -> str:
    return name.strip().casefold()


def valid_text(value, maximum=None) -> bool:
    return isinstance(value, str) and bool(value.strip()) and (maximum is None or len(value) <= maximum)


def _valid_v1(data: dict) -> bool:
    """Check the whole register before any tool can use even one entry."""
    if (not isinstance(data.get("generation"), str)
            or any(type(data.get(k)) is not int for k in ("revision", "access_revision"))):
        return False
    if not STATE.fullmatch(state_of(data)):
        return False
    for key in ("archives", "agents", "changes"):
        if not isinstance(data.get(key), list) or not all(isinstance(item, dict) for item in data[key]):
            return False

    count = len(data["archives"])
    if data["revision"] < count or (count == 0 and data["revision"] != 0):
        return False

    folders, names, active_prefixes = set(), set(), set()
    for entry in data["archives"]:
        if (not valid_text(entry.get("name"), ARCHIVE_NAME_MAX)
                or entry.get("storage") != STORAGE
                or not valid_text(entry.get("root_id"))
                or not isinstance(entry.get("prefix"), str) or not PREFIX.fullmatch(entry["prefix"])
                or not valid_text(entry.get("keeper_role"), ROLE_MAX)
                or not valid_text(entry.get("keeper_name"), AGENT_NAME_MAX)
                or entry.get("status") not in STATUSES
                or any(not isinstance(entry.get(k), str)
                       for k in ("place", "holds", "added", "keeper_since"))):
            return False
        folder = (entry["storage"], entry["root_id"])
        key = entry["name"].strip()
        if folder in folders or name_key(key) == "all" or key in names:
            return False
        folders.add(folder)
        names.add(key)
        if entry["status"] == "active":
            if entry["prefix"] in active_prefixes:
                return False
            active_prefixes.add(entry["prefix"])

    # Access lists store the exact registered spelling, even for a folded lookup.
    registered = {entry["name"] for entry in data["archives"]}
    access = {}
    for agent in data["agents"]:
        role = agent.get("role")
        if (not valid_text(role, ROLE_MAX) or role in access
                or not valid_text(agent.get("name"), AGENT_NAME_MAX)
                or ("set" in agent and not isinstance(agent["set"], str))):
            return False
        listed = agent.get("archives")
        if listed == "all":
            access[role] = registered
        elif isinstance(listed, list) and all(isinstance(name, str) and name in registered for name in listed):
            access[role] = set(listed)
        else:
            return False
    return all(entry["name"] in access.get(entry["keeper_role"], ()) for entry in data["archives"])


def _checksum(data: dict) -> str:
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _file_bytes(data: dict, check: str) -> bytes:
    # Sorting every object makes key order verifiable even after parsing.
    return json.dumps(dict(data, check=check), sort_keys=True, ensure_ascii=False,
                      indent=1, allow_nan=False).encode("utf-8")


def _unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def _reject_constant(value):
    raise ValueError(value)


def read(folder: Path) -> dict | None:
    """Read one complete version without creating a folder or taking a lock."""
    try:
        raw = (folder / FILE).read_bytes()
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
        if not isinstance(data, dict) or type(data.get("register")) is not int or data["register"] < 1:
            raise RegisterError("unreadable", _UNREADABLE)
        if data["register"] == 1:
            check = data.pop("check", None)
            if (not isinstance(check, str) or check != _checksum(data) or not _valid_v1(data)
                    or len(data["changes"]) > KEEP_CHANGES or raw != _file_bytes(data, check)):
                raise RegisterError("unreadable", _UNREADABLE)
        return data
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as exc:
        raise RegisterError("unreadable", _UNREADABLE) from exc


def new_register() -> dict:
    alphabet = string.ascii_lowercase + string.digits
    return {
        "register": KNOWN,
        "generation": "".join(secrets.choice(alphabet) for _ in range(4)),
        "revision": 0,
        "access_revision": 0,
        "archives": [],
        "agents": [],
        "changes": [],
    }


def state_of(data: dict | None) -> str:
    if data is None:
        return "0"
    return f"{data['generation']}-{data['revision']}-{data['access_revision']}"


def parse_state(word) -> tuple[str, int, int] | None:
    if isinstance(word, str):
        word = word.strip()
        if word == "0":
            return None
        match = STATE.fullmatch(word)
        if match:
            generation, revision, access = match.groups()
            # Python also refuses excessively long decimal strings.
            with contextlib.suppress(ValueError):
                return generation, int(revision), int(access)
    raise RegisterError("bad_state", "That is not a state, so call `archives` again.")


@contextlib.contextmanager
def locked(folder: Path):
    """Hold the same lock file across the caller's read, change and replacement."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        lock = (folder / LOCK).open("a")
    except OSError as exc:
        raise RegisterError("cannot_write", _CANNOT_WRITE) from exc

    with lock:
        deadline = time.monotonic() + LOCK_WAIT
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RegisterError("busy", "The register is busy, please try again.")
                time.sleep(min(0.05, remaining))
            except OSError as exc:
                raise RegisterError("cannot_write", _CANNOT_WRITE) from exc
        yield


def write(folder: Path, data: dict) -> None:
    """Replace the register while the caller holds locked(folder)."""
    if data["register"] > KNOWN:
        raise RegisterError("newer", "The plugin must be updated before you try again.")

    temp = folder / f"{FILE}.{os.getpid()}.tmp"
    try:
        data = dict(data, changes=data["changes"][-KEEP_CHANGES:])
        data.pop("check", None)
        raw = _file_bytes(data, _checksum(data))
        with temp.open("wb") as target:
            target.write(raw)
            target.flush()
            os.fsync(target.fileno())
        directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.replace(temp, folder / FILE)
            # Replacement committed the change. A sync error cannot undo it.
            with contextlib.suppress(OSError):
                os.fsync(directory)
        finally:
            with contextlib.suppress(OSError):
                os.close(directory)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)
        raise RegisterError("cannot_write", _CANNOT_WRITE) from exc
