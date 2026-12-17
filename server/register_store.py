"""Storage and state words for the register of archives."""
import contextlib
import fcntl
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


def read(folder: Path) -> dict | None:
    """Read one complete version without creating a folder or taking a lock."""
    try:
        with (folder / FILE).open(encoding="utf-8") as source:
            data = json.load(source)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as exc:
        raise RegisterError("unreadable", _UNREADABLE) from exc

    # JSON booleans are not version numbers, even though bool subclasses int.
    if not isinstance(data, dict) or type(data.get("register")) is not int:
        raise RegisterError("unreadable", _UNREADABLE)
    if data["register"] == 1 and (
        not isinstance(data.get("generation"), str)
        or type(data.get("revision")) is not int
        or type(data.get("access_revision")) is not int
        or any(not isinstance(data.get(key), list) for key in ("archives", "agents", "changes"))
    ):
        raise RegisterError("unreadable", _UNREADABLE)
    return data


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
        match = re.fullmatch(r"([a-z0-9]{4})-([0-9]+)-([0-9]+)", word)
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
        data["changes"] = data["changes"][-KEEP_CHANGES:]
        with temp.open("w", encoding="utf-8") as target:
            json.dump(data, target, ensure_ascii=False, indent=1)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp, folder / FILE)
        directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)
        raise RegisterError("cannot_write", _CANNOT_WRITE) from exc
