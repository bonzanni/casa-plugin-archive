"""The archive skill's reference files, read by name for ``read_reference``.

An agent may not read the plugin's directory with its own file tools, so the
references reach it through this module. Only the names in ``NAMES`` are ever
turned into a path.
"""
from __future__ import annotations

from pathlib import Path

NAMES = ("baseline-v1", "corrections", "define-archive", "guide-template", "readme-template",
         "changelog", "migrate-legacy", "register")

_DIR = Path(__file__).resolve().parent.parent / "skills" / "archive" / "references"


def _path(name: str) -> Path:
    if name not in NAMES:
        raise KeyError(f"There is no reference called {name!r}; the references are: {', '.join(NAMES)}.")
    return _DIR / f"{name}.md"


def read(name: str) -> str:
    """The text of reference ``name``; an unknown name raises KeyError listing NAMES."""
    return _path(name).read_text(encoding="utf-8")


def read_bytes(name: str) -> bytes:
    return _path(name).read_bytes()
