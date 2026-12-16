"""No tracked Markdown file may hold a marker Casa's install scan refuses.

Casa installs a plugin as a specialist's dependency only when no ``*.md``
anywhere in its tree, vendored files included, holds template or include
syntax, one of Casa's own prompt delimiters, or anything that looks like an
HTML tag. The refusal names no file, so this test does.
"""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# Copied from ha-casa-app, casa/rootfs/opt/casa/authored_markers.py
# (TEMPLATE_MARKERS, STRUCTURAL_MARKERS, HTML_TAG_OPEN_RE and the test in
# contains_forbidden_marker). casa/rootfs/opt/casa/specialist_install.py runs
# that scan over every *.md of a sourced plugin tree. Keep these in step with
# that file; do not import from it.
TEMPLATE_MARKERS = (
    "${", "{{", "}}", "{%", "%}", "{#", "#}", "!include",
)
STRUCTURAL_MARKERS = (
    "<platform_frame>", "</platform_frame>", "<role_identity>",
    "</role_identity>", "<persona>", "</persona>", "<role_doctrine>",
    "</role_doctrine>", "<safety_kernel>", "</safety_kernel>",
)
HTML_TAG_OPEN_RE = re.compile(r"<\s*/?\s*[A-Za-z]")


def markers(text: str) -> list[str]:
    """Every forbidden marker in ``text``, as "line N: marker"."""
    found = []
    for number, line in enumerate(text.split("\n"), start=1):
        lowered = line.lower()
        found += [f"line {number}: {m}" for m in TEMPLATE_MARKERS + STRUCTURAL_MARKERS if m.lower() in lowered]
    # The tag pattern may run over a line end ("<" then a letter on the next line).
    found += [f"line {text.count(chr(10), 0, m.start()) + 1}: {m.group()!r}" for m in HTML_TAG_OPEN_RE.finditer(text)]
    return found


def tracked_markdown() -> list[Path]:
    """Every tracked ``*.md``; in a tree without git (an export), every one there is."""
    try:
        listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", "*.md"],
                                check=True, capture_output=True, text=True).stdout
        paths = [ROOT / name for name in listed.split("\0") if name]
    except (OSError, subprocess.CalledProcessError):
        paths = []
    if not paths:
        paths = [p for p in ROOT.rglob("*.md") if ".pytest_cache" not in p.parts]
    return sorted(p for p in paths if p.is_file())


def test_the_copied_patterns_refuse_what_casa_refuses():
    for bad in ("a <date> b", "</div", "< br", "a < b", "${x}", "{{x}}", "{% if %}", "{# note #}",
                "!include other.md", "<PERSONA>", "<\nb"):
        assert markers(bad), bad
    for fine in ("<!-- a comment -->", "2 < 3", "none of < > : / |", "{date}_{slug}_{id}.pdf", "a -> b"):
        assert markers(fine) == [], fine


def test_the_walk_finds_the_skill_the_references_the_readme_and_vendored_files():
    names = {p.relative_to(ROOT).as_posix() for p in tracked_markdown()}
    assert {"README.md", "skills/archive/SKILL.md", "skills/archive/references/baseline-v1.md",
            "server/VENDORED.md"} <= names
    assert any(name.startswith("server/vendor/") for name in names)


@pytest.mark.parametrize("path", tracked_markdown(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_tracked_markdown_file_holds_a_marker_casa_refuses(path):
    found = markers(path.read_text(encoding="utf-8"))
    assert found == [], f"{path.relative_to(ROOT)}: {found[:5]}"
