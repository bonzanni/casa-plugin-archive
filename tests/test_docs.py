"""The skill's text, held to the code it describes.

The skill and its references are what an agent reads; these tests keep the
worked examples valid and the stated names, values and limits equal to the
ones the tools enforce.
"""
import re
from pathlib import Path

import yaml

import index
import references
import textcopy
import vocab
from cards import check_card
from fixtures import SHA256, card, index_with
from index import check_index

_SKILL = Path(__file__).resolve().parent.parent / "skills" / "archive"
CARD_NAME = "2026-06-30_share-purchase-agreement_th-91be07.md"
TOOLS = ("read_reference", "pdf_to_text", "page_image", "set_page_text", "check", "index_row")


def read(name: str) -> str:
    """A file of the skill, by its path under skills/archive."""
    return (_SKILL / name).read_text(encoding="utf-8")


def ref(name: str) -> str:
    """A reference file, as read_reference gives it."""
    return references.read(name)


def fenced(text: str, marker: str) -> str:
    """The content of the four-backtick fence that directly follows the line
    ``<!-- marker -->`` (a card holds a three-backtick fence of its own)."""
    lines = text.split("\n")
    at = lines.index(f"<!-- {marker} -->")
    assert lines[at + 1] == "````", f"a four-backtick fence must follow <!-- {marker} -->"
    end = lines.index("````", at + 2)
    return "\n".join(lines[at + 2:end]) + "\n"


# --- the brief's cases ---------------------------------------------------------

def test_size_limits():
    assert len(read("SKILL.md").splitlines()) <= 120 and len(ref("baseline-v1").splitlines()) <= 200

def test_the_worked_card_and_index_pass_the_check():
    assert check_card(fenced(ref("baseline-v1"), "card-example"), CARD_NAME) == []
    assert check_index(fenced(ref("baseline-v1"), "index-example")) == []

def test_baseline_lists_every_vocabulary_value():
    text = ref("baseline-v1")
    for value in vocab.TYPES | vocab.STATUSES | vocab.ROLES | vocab.RETENTION | vocab.TEXT_STATUSES:
        assert f"`{value}`" in text

def test_skill_points_at_every_reference_and_tool():
    text = read("SKILL.md")
    for name in references.NAMES: assert name in text
    for tool in TOOLS: assert tool in text

def test_no_agent_is_named_and_no_removed_machinery_returns():
    everything = read("SKILL.md") + "".join(ref(n) for n in references.NAMES)
    for word in ("Ellen", "lawyer", "unconfirmed:", "ocr-checked", "confirm |"): assert word not in everything

def test_the_guide_template_declares_the_baseline():
    assert ref("guide-template").splitlines()[2] == "Follows baseline: casa-archive v1"

def test_examples_are_fictional():
    assert "Test Holding B.V." in ref("baseline-v1")


# --- the examples and the code agree -------------------------------------------

def test_the_worked_index_row_is_the_worked_cards_row():
    worked = fenced(ref("baseline-v1"), "card-example")
    assert index.index_row(worked) in fenced(ref("baseline-v1"), "index-example").splitlines()

def test_the_worked_card_is_the_fixture_card_in_substance():
    # Same id, date, title, type, status, parties and original file name.
    assert index.index_row(fenced(ref("baseline-v1"), "card-example")) == index.index_row(card())

def _levels(found):
    return [(f.level, f.code) for f in found]

def _one_edit(text: str, old_text: str, new_text: str) -> str:
    """Drive's edit_text_file: old_text has to be in the file exactly once."""
    assert text.count(old_text) == 1
    return text.replace(old_text, new_text)

def test_a_filing_is_one_index_edit_and_leaves_no_problem():      # ruling R10
    # As the baseline says: the new row goes after the table's last row, the
    # generated line is left for tidy-up, and check only warns about the count.
    worked = fenced(ref("baseline-v1"), "index-example")
    last = index.index_row(fenced(ref("baseline-v1"), "card-example"))
    new = index.index_row(card(id="th-77d210", date="2026-09-01", title="Amendment agreement"))
    assert _levels(check_index(_one_edit(worked, last, last + "\n" + new))) == [("warning", "count_mismatch")]
    separator = "|---|---|---|---|---|---|---|"
    assert _levels(check_index(_one_edit(index_with(rows=0), separator, separator + "\n" + new))) == [
        ("warning", "count_mismatch")]

def test_a_legacy_dump_listed_as_migrate_legacy_says_passes_the_check():
    # A spreadsheet original and its legacy text dump: no page-marked text on either entry.
    files = ('\n  - role: "original"'
             '\n    path: "10-Corporate/2026-01-15_cap-table_th-91be07.xlsx"'
             '\n    format: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"'
             '\n    bytes: "20480"'
             f'\n    sha256: "{SHA256}"'
             '\n    text_status: "none"'
             '\n  - role: "text"'
             '\n    path: "10-Corporate/_records/2026-01-15_cap-table_th-91be07.text.md"'
             '\n    text_status: "none"')
    assert check_card(card(date="2026-01-15", files=files), "2026-01-15_cap-table_th-91be07.md") == []

def test_baseline_states_the_names_and_limits_the_code_enforces():
    text = ref("baseline-v1")
    assert index.HEADER_ROW in text
    for limit in (vocab.INDEX_MAX_ROWS, vocab.INDEX_MAX_BYTES, vocab.CARD_WARN_BYTES):
        assert f"{limit:,}" in text
    for name in vocab.REQUIRED + textcopy.HEADER_KEYS + tuple(vocab.ACCESS):
        assert f"`{name}`" in text
    for marker in ("[p.N]", "[p.N | scan]", "[p.N | unreadable]"):
        assert f"`{marker}`" in text

def test_the_code_knows_the_shape_of_every_field_in_the_baseline_table():
    text = ref("baseline-v1")
    table = text[text.index("| Field | Needed |"):text.index("| Vocabulary | Values |")]
    rows = [row for row in table.splitlines()[2:] if row.startswith("|")]
    named = {name for row in rows for name in re.findall(r"`([a-z_]+)`", row.split("|")[1])}
    known = set(vocab.ONE_VALUE) | set(vocab.LIST_FIELDS) | {"files"}
    assert named and named <= known, named - known
    for name in known:
        assert f"`{name}`" in text, name
    check = text[text.index("## What `check` reports"):]
    for name in vocab.LIST_FIELDS:
        assert f"`{name}`" in check, name

def test_the_skill_declares_its_name_and_when_to_use_it():
    lines = read("SKILL.md").splitlines()
    assert lines[0] == "---"
    front = yaml.safe_load("\n".join(lines[1:lines.index("---", 1)]))
    assert front["name"] == "archive" and front["description"].startswith("Use when")

def test_the_changelog_lists_the_first_version():
    assert "v1 — 2026-12-15 — first version" in ref("changelog")
    assert vocab.BASELINE in ref("changelog")


def test_readme_names_every_tool_and_the_limits():
    readme = (_SKILL.parent.parent / "README.md").read_text(encoding="utf-8")
    for tool in TOOLS:
        assert f"`{tool}`" in readme, tool
    for phrase in ("amd64", "AGPL-3.0-or-later", "not legal advice", "Google Drive plugin", "`edit`"):
        assert phrase in readme, phrase
