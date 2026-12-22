import pytest

from cards import CardError, check_card
from fixtures import SHA256, card, index_with, missing_card
from index import HEADER_ROW, check_index, index_row


def codes(text):
    return [f.code for f in check_index(text)]


# --- the brief's exact cases -------------------------------------------------

def test_row_for_the_fixture_card():
    assert index_row(card()) == ("| th-91be07 | 2026-06-30 | Share Purchase Agreement relating to Target B.V. | contract | final "
                                 "| Test Holding B.V.; Buyer Ltd | 2026-06-30_share-purchase-agreement_th-91be07.pdf |")

def test_pipe_and_line_break_in_a_title_stay_one_row():      # Review Focus 4
    row = index_row(card(title="Loan A | B\nsecond line"))
    assert row.count("|") == 8 and "Loan A / B second line" in row

def test_same_card_always_gives_the_same_row():
    assert index_row(card()) == index_row(card())

def test_missing_card_names_where_the_original_is():
    assert "| missing: paper: safe at home |" in index_row(missing_card())

def test_a_card_with_problems_gives_no_row():
    with pytest.raises(CardError) as e:
        index_row(card(status="finished"))
    assert "bad_value:status" in str(e.value)
    assert e.value.code == "card_has_problems"

def test_index_caps():
    assert [f.code for f in check_index(index_with(rows=151))] == ["too_many_rows"]
    assert "too_big" in [f.code for f in check_index(index_with(rows=140, pad_to_bytes=20_001))]

def test_index_built_from_rows_is_clean():
    assert check_index(index_with(rows=3)) == []


# --- the rest ----------------------------------------------------------------

def test_fixtures_are_valid():
    assert check_card(missing_card()) == []
    assert len(index_with(rows=151).encode()) < 20_000
    assert len(index_with(rows=5, pad_to_bytes=5_000).encode()) >= 5_000

def test_title_en_is_added_in_parentheses():
    row = index_row(card(title="Aandelenkoopovereenkomst", language="nl",
                         title_en="Share Purchase Agreement"))
    assert "| Aandelenkoopovereenkomst (Share Purchase Agreement) |" in row

def test_whitespace_runs_become_one_space():
    assert "| Loan A B C |" in index_row(card(title="Loan  A\t\tB \n C"))

def test_unreadable_card_has_no_row():
    with pytest.raises(CardError) as e:
        index_row("no header here")
    assert e.value.code == "card_has_problems" and "no_header" in str(e.value)

def test_no_title():
    text = index_with(rows=2).replace("# 50-Contracts", "50-Contracts", 1)
    assert codes(text) == ["no_title"]

def test_no_generated_line():
    lines = [l for l in index_with(rows=2).split("\n") if not l.startswith("Generated")]
    assert codes("\n".join(lines)) == ["no_generated_line"]

def test_no_header_row():
    text = index_with(rows=2).replace(HEADER_ROW, "| ID | Date |")
    got = codes(text)
    assert "no_header_row" in got

def test_broken_row_names_its_line_number():
    lines = index_with(rows=3).split("\n")
    lines[7] = "| th-000002 | only | three |"
    assert codes("\n".join(lines)) == ["broken_row:8"]

def test_separator_row_is_not_broken_or_a_record():
    assert codes(index_with(rows=0)) == []

SEPARATOR = "|---|---|---|---|---|---|---|"


@pytest.mark.parametrize("change", [
    (SEPARATOR, "|---|---|"),                           # too short: Markdown no longer sees a table
    (SEPARATOR, SEPARATOR + "---|"),                    # too long
    (SEPARATOR + "\n", ""),                             # gone
    (HEADER_ROW + "\n", HEADER_ROW + "\n\n"),           # not directly under the header
], ids=["short", "long", "gone", "a-line-apart"])
def test_the_header_row_needs_its_separator_line_directly_under_it(change):
    text = index_with(rows=3)
    assert text.count(change[0]) == 1
    found = check_index(text.replace(*change))
    # With a blank line in between, what follows it stands outside the table as well.
    assert [(f.level, f.code) for f in found] == [("problem", "no_header_row")] + (
        [("problem", "broken_row:7")] if change[1].endswith("\n\n") else [])
    assert "separator" in found[0].message and SEPARATOR in found[0].message and "line 5" in found[0].message


# --- the records table is one block: header, separator, rows, nothing between ---

def test_a_separator_whose_first_pipe_was_mistyped_is_no_separator():
    # "l---|---|..." where the first "|" belongs: Markdown shows no table at all.
    found = check_index(index_with(rows=3).replace(SEPARATOR, "l" + SEPARATOR[1:]))
    assert [(f.level, f.code) for f in found] == [("problem", "no_header_row"), ("problem", "broken_row:7"),
                                                  ("warning", "row_without_pipe:6")]   # and it says how to mend it


def test_rows_parted_from_their_table_by_a_blank_line_are_reported_once():
    found = check_index(index_with(rows=3).replace(SEPARATOR + "\n", SEPARATOR + "\n\n"))
    assert [(f.level, f.code) for f in found] == [("problem", "broken_row:8")]
    assert "blank line" in found[0].message and "line 8" in found[0].message
    lines = index_with(rows=4).split("\n")
    lines.insert(8, "")                                   # between the second and the third row
    assert [f.code for f in check_index("\n".join(lines))] == ["broken_row:10"]


@pytest.mark.parametrize("row", ["| th-000002 | 2026-06-30 | Agreement 2 | contract | final | Test Holding B.V. | agreement-2.pdf",
                                 "| th-000002 | 2026-06-30 | Agreement 2 | contract | final | Test Holding B.V. | agreement-2.pdf | x"])
def test_a_row_ends_with_a_pipe(row):
    lines = index_with(rows=3).split("\n")
    lines[7] = row
    assert [f.code for f in check_index("\n".join(lines))] == ["broken_row:8"]


def test_an_index_as_google_docs_saves_it_is_one_table():
    text = index_with(rows=3).replace(SEPARATOR, "| :---- | :---- | :---- | :---- | :---- | :---- | :---- |")
    text = text.replace("# 50", "\\# 50", 1).replace("_records/", "\\_records/", 1).replace("|", "\\|")
    assert "\\| th-000001 \\|" in text and codes(text) == []


@pytest.mark.parametrize("separator", ["| --- | --- | --- | --- | --- | --- | --- |", "|:---|:---|:---|:--:|---:|---|---|",
                                       "| :---- | :---- | :---- | :---- | :---- | :---- | :---- |"])
def test_a_separator_line_of_seven_cells_may_be_written_any_way_markdown_allows(separator):
    assert codes(index_with(rows=3).replace(SEPARATOR, separator)) == []
    assert codes(index_with(rows=0).replace(SEPARATOR, separator)) == []


def test_each_table_of_a_long_index_needs_its_own_separator_line():
    first, rows = index_with(rows=2), "| th-00000a | 2027-01-05 | Agreement 10 | contract | final | Test Holding B.V. | agreement-10.pdf |\n"
    second = "\n## 2027\n\n" + HEADER_ROW + "\n" + SEPARATOR + "\n" + rows
    assert [(f.level, f.code) for f in check_index(first + second)] == [("warning", "count_mismatch")]
    found = [f for f in check_index(first + second.replace(SEPARATOR + "\n", "")) if f.level == "problem"]
    assert [f.code for f in found] == ["no_header_row"] and "line 12" in found[0].message


def test_duplicate_id_reported_once():
    lines = index_with(rows=3).split("\n")
    lines[8] = lines[8].replace("th-000003", "th-000001")
    assert codes("\n".join(lines)) == ["duplicate_id:th-000001"]

def test_a_stale_count_is_a_warning_not_a_problem():      # ruling R10
    # A filing adds a row in one edit; the generated line is refreshed at tidy-up.
    text = index_with(rows=3).replace("3 records", "2 records")
    found = check_index(text)
    assert [(f.level, f.code) for f in found] == [("warning", "count_mismatch")]
    assert "tidy-up" in found[0].message and "2" in found[0].message and "3" in found[0].message

def test_a_stale_count_does_not_hide_a_problem():
    lines = index_with(rows=3).replace("3 records", "2 records").split("\n")
    lines[8] = lines[8].replace("th-000003", "th-000001")
    assert [(f.level, f.code) for f in check_index("\n".join(lines))] == [
        ("problem", "duplicate_id:th-000001"), ("warning", "count_mismatch")]

def test_see_also_rows_count_for_caps_not_for_ids_or_n():
    base = index_with(rows=150).rstrip("\n")
    see = "\n".join(f"→ see also th-{n:06x}" for n in range(3))
    assert codes(base + "\n" + see + "\n") == ["too_many_rows"]
    assert codes(index_with(rows=3).rstrip("\n") + "\n→ see also elsewhere\n") == []

def test_findings_are_problems_in_listed_order():
    text = "no title\n| a | b |\n"
    found = check_index(text)
    assert [f.code for f in found] == ["no_title", "no_generated_line", "no_header_row", "broken_row:2"]
    assert {f.level for f in found} == {"problem"}

def test_index_with_google_docs_escapes_is_read_through_unescape():
    text = index_with(rows=3)
    text = text.replace("# 50", "\\# 50", 1).replace("_records/", "\\_records/", 1)
    assert codes(text) == []


# --- a row never drops what the card says ------------------------------------

@pytest.mark.parametrize("change", [
    ('title: "Share Purchase Agreement relating to Target B.V."', 'title:\n  - "Share Purchase Agreement relating to Target B.V."'),
    ('title: "Share Purchase Agreement relating to Target B.V."', 'title: " "'),
    ('parties:\n  - "Test Holding B.V."\n  - "Buyer Ltd"', 'parties: "Buyer Ltd"'),
    ('parties:\n  - "Test Holding B.V."\n  - "Buyer Ltd"', 'parties:\n  - " "'),
    ('status: "final"\n', 'status: "withdrawn"\nstatus: "final"\n'),
])
def test_a_card_whose_row_would_lose_something_has_no_row(change):
    assert change[0] in card()
    with pytest.raises(CardError) as e:
        index_row(card().replace(*change))
    assert e.value.code == "card_has_problems"

def test_a_row_of_a_checked_card_has_its_title_and_its_parties():
    cells = [c.strip() for c in index_row(card()).strip("|").split("|")]
    assert cells[2] and cells[5] == "Test Holding B.V.; Buyer Ltd"

def test_too_big_measures_the_stored_bytes_not_the_text_after_escapes():
    import re
    text = index_with(rows=100, pad_to_bytes=19_990)
    stored = re.sub(r"([0-9])\.", r"\1\\.", text)        # as Google Docs saves it
    assert len(text.encode()) <= 20_000 < len(stored.encode())
    assert codes(text) == []
    found = [f for f in check_index(stored) if f.code == "too_big"]
    assert len(found) == 1 and str(len(stored.encode())) in found[0].message

def test_the_no_title_message_uses_the_skills_placeholder_notation():
    message = check_index(index_with(rows=2).replace("# 50-Contracts", "50-Contracts", 1))[0].message
    assert "# {folder name}" in message and "<" not in message


# --- warnings about lines Markdown shows otherwise than check reads them ------

def levels(text):
    return [(f.level, f.code) for f in check_index(text)]


@pytest.mark.parametrize("indent", ["    ", "\t", "     ", "  \t"])
def test_a_table_line_indented_like_code_is_a_warning(indent):
    lines = index_with(rows=3).split("\n")
    lines[7] = indent + lines[7]
    found = check_index("\n".join(lines))
    assert [(f.level, f.code) for f in found] == [("warning", "indented_line:8")]
    assert "line 8" in found[0].message and "code" in found[0].message


@pytest.mark.parametrize("indent", [" ", "  ", "   "])
def test_up_to_three_spaces_before_a_table_line_are_fine(indent):
    lines = index_with(rows=3).split("\n")
    lines[7] = indent + lines[7]
    assert levels("\n".join(lines)) == []


def test_an_indented_run_of_table_lines_is_one_warning():
    lines = index_with(rows=3).split("\n")
    for n in range(4, 9):
        lines[n] = "    " + lines[n]                       # header, separator and rows
    assert levels("\n".join(lines)) == [("warning", "indented_line:5")]


def test_a_separator_line_directly_under_another_is_a_warning():
    text = index_with(rows=3).replace(SEPARATOR, SEPARATOR + "\n" + SEPARATOR, 1)
    found = check_index(text)
    assert [(f.level, f.code) for f in found] == [("warning", "repeated_separator:7")]
    assert "line 7" in found[0].message


def test_repeated_separators_are_warnings_without_a_duplicate_id():
    text = index_with(rows=3).replace(SEPARATOR, "\n".join([SEPARATOR] * 3), 1)
    assert levels(text) == [("warning", "repeated_separator:7"), ("warning", "repeated_separator:8")]


def test_a_separator_line_between_rows_is_not_a_repeated_one():
    lines = index_with(rows=3).split("\n")
    lines.insert(8, SEPARATOR)
    assert [code for level, code in levels("\n".join(lines)) if level == "problem"] == []
    assert ("warning", "repeated_separator:9") not in levels("\n".join(lines))


@pytest.mark.parametrize("row", [
    "th-000004 | 2026-06-30 | Agreement 4 | contract | final | Test Holding B.V. | agreement-4.pdf |",
    "th-000004 | 2026-06-30 | Agreement 4 | contract | final | Test Holding B.V. | agreement-4.pdf",
], ids=["closing-pipe", "no-closing-pipe"])
def test_a_row_without_its_opening_pipe_under_the_table_is_a_warning(row):
    for apart in ("", "\n"):                               # directly under the table, or a blank line further
        text = index_with(rows=3).rstrip("\n") + "\n" + apart + row + "\n"
        found = check_index(text)
        line = 10 + bool(apart)
        assert [(f.level, f.code) for f in found] == [("warning", f"row_without_pipe:{line}")], apart
        assert f"line {line}" in found[0].message


@pytest.mark.parametrize("line", [
    "A note: the 2019 papers are in the safe.",
    "th-000004 | contract | final | agreement-4.pdf |",           # five pipes
    "## 2027",
    "→ see also 10-Corporate",
    "<!-- kept | by hand | below -->",                              # four pipes
], ids=["note", "five-pipes", "heading", "see-also", "comment"])
def test_any_other_line_outside_the_table_stays_accepted_without_comment(line):
    assert levels(index_with(rows=3).rstrip("\n") + "\n\n" + line + "\n") == []


def test_six_pipes_above_the_table_are_not_a_row():
    text = index_with(rows=3).replace("Generated from", "a | b | c | d | e | f | g\n\nGenerated from", 1)
    assert levels(text) == []


def test_the_new_warnings_are_never_problems():
    lines = index_with(rows=3).split("\n")
    lines[7] = "\t" + lines[7]
    text = "\n".join(lines).replace(SEPARATOR, SEPARATOR + "\n" + SEPARATOR, 1)
    text = text.rstrip("\n") + "\nth-000009 | 2026-06-30 | A | contract | final | B | c.pdf |\n"
    assert {level for level, _ in levels(text)} == {"warning"}
    assert sorted(code.split(":")[0] for _, code in levels(text)) == ["indented_line", "repeated_separator", "row_without_pipe"]


def test_row_uses_the_only_original_even_during_a_change():
    stage = card().split("files:")[1].split('  - role: "text"')[0]
    stage = stage.replace('"original"', '"partly-signed"').replace('.pdf"', '.partly-signed.pdf"')
    text = card().replace("files:\n", "files:" + stage.replace(SHA256, "a" * 64)) + "- 2026-12-19 | keeper | edit | under way: swap\n"
    assert index_row(text) == index_row(card())
    with pytest.raises(CardError):
        index_row(text.replace('"partly-signed"', '"original"'))
