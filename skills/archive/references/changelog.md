# Baseline versions

The baseline is the set of rules an archive follows. It has its own whole-number version, separate from this plugin's version. A whole-number version is for a change an older reader would misread. A plugin release can also revise the text of a version without changing its number: the format stays, what a keeper does before it writes changes, and the text's second line gives its date (`Text of 2026-12-16 (plugin 0.1.1)`; the first text of v1 has no such line). An archive says which version it follows on line 3 of its `GUIDE.md` (`Follows baseline: casa-archive v1`), and which text by the copy in `_archive/baseline-v1.md`. This plugin carries the full rules of every version listed here, so you can read and keep an older archive by its own rules.

## Versions

- v1 — 2026-12-15 — first version. Rules: reference `baseline-v1`.
  - Text of 2026-12-16 (plugin 0.1.1). No change to the format: every card, index and text copy written under the first text still parses, and an agent with the first text can still read and edit what this text writes. What changed:
    - `[p.N | scan]` means one thing: an agent read the page from its image. A text copy never holds a machine's reading of a page image (a scanner's text layer, OCR from an older archive, Drive's reading of a PDF), and the image is the authority also on a page with text. `pdf_to_text` never gives `scan`; it marks `unreadable` every page whose text it can tell is stored with a picture of the page, and every page that is mostly a picture with fewer than 200 characters of text. It says why each page is on `look_at` (`why`) and lists the pages with small images (`small_images`). `page_image` shows a page at up to 200 dpi, or its top or bottom half (`part`) at up to 300 dpi.
    - New in "The record card": what a card may say (signatures from the page image, parties, the date, operative terms, numbers, what comes from outside, `superseded` and its successor, "not held" going stale, the re-read that ends a filing), shared documents, and same bytes, same text. The `date` field is the day the document was signed, issued or adopted, as its own date line gives it. A Summary has 40 to 150 words.
    - The keeper is named by name and role; `filed_by`, History and log lines carry the role. `guide-template` carries a default rule for restricted records.
    - `check` measures a card's size without its History, and warns about three kinds of index line Markdown shows otherwise than they are read.
    - Smaller rules: a page left out of a text copy on purpose, a qualifier in `title_en`, `retention_start` of a superseded record, a five-line `MATTER.md`, coarse section maps, the names of a split section's halves, log lines written in groups, a date alone on a migrated log line.

## Upgrading an archive to the text of 2026-12-16

An archive filed under the first text of v1 (its `_archive/baseline-v1.md` has no date line) is brought up to this text by its keeper, never silently, as one batch proposed to the operator: what you will do, to how many records (the cards' `text_status` shows which have pages read from an image or not read), and what stays as it is. Propose in the same batch the two GUIDE changes this text brings, where the GUIDE lacks them: the keeper line with the keeper's role (`Keeper: Sam (specialist:law)`), and the default rule for restricted records from `guide-template`; each is a GUIDE change with its `guide` line in the log. Line 3 of the GUIDE does not change. Originals are not touched. After the operator agrees, do steps 1 and 2 for every page-marked text copy in the archive, then steps 3 to 5.

Find the text copies themselves, not through the indexes: an index can lack the row of a filing that was interrupted. Drive `search_files` with `'{root id}' in ancestors and title = '_records'` (a part in curly brackets stands for a value, here the id of the archive's root folder, and is written without the brackets) gives every `_records/` folder of the archive, and `parentId = '{folder id}'` lists what one holds; follow every `nextPageToken` of each search, with `orderBy` "modifiedTime desc". A file there whose name ends `.text.md` is a text copy, and the card that lists it under `files` is in the same folder. A text copy no card lists is an orphan: report it, as at tidy-up. A text copy whose header names `casa-archive 0.1.1` or later as its `converter` was made under this text: leave it as it is.

1. **Find the PDF the copy was made from**: the file of its record whose `sha256` is the copy's `source_sha256`. A record can hold more than one PDF with a text copy (a translation beside the original), and only an `original` entry must record its hash: for another PDF of the record, Drive `download_file` returns the `sha256` to compare. A copy whose source is not among the record's files is reported, not compared with another file.
2. **Run `pdf_to_text` on that PDF, and go through the stored copy page by page**, each by the marker it has in the stored copy:

| The stored page is | What you do |
|---|---|
| `unreadable`, holding the bracketed line of a page left out on purpose | Nothing: it stays as it is |
| `scan`, rewritten under a GUIDE rule that already forbade a machine's reading; the History line of that rewrite is the evidence (a `Reading:` line that only says "read from a scan" is not: the first text called a compared scanner layer a reading too) | Nothing: it stays as it is |
| any other `scan` | Read the page from its image and write it with `set_page_text`: your reading, state `scan`; where you cannot read the image, state `unreadable` with empty text. Either way the stored text goes, since it may be a scanner's |
| `[p.N]` or `unreadable`, and the new run gives the page another state or another body | Look at the page's image and write the page with `set_page_text`: your reading, state `scan`; where you cannot read the image, state `unreadable` with the body the new run gives |
| `[p.N]` or `unreadable`, and the new run gives the same state and body | It stays, unless the new run lists the page under reason 1, 2 or 3 of `baseline-v1` ("The text copy": `not read yet: read it from the image`, `an image is drawn over part of the text: go by the image`, `the text reads oddly`): then look at its image, and write it out where the image shows something else |

   The new run never gives `scan`, so it says nothing about a stored `scan` page: the second and third rows decide those. This upgrade does not repeat the look at pages listed only under reasons 4 to 8 or in `small_images`: plugin 0.1.0 listed those pages too (or they carry only a small image), and the filing rule that such a page is looked at, and written out where an image holds words, applied when the record was filed.
3. **The card follows the copy**: its `Reading:` line and the entry's `text_status` are brought up to date, with a History line (`text`).
4. **`_archive/baseline-v1.md` is replaced last**, so that the archive's copy says it follows this text only once it does: Drive `update_file` renames the old copy `baseline-v1_text-of-2026-12-15.md`, and `create_file` puts this text in `_archive/` as `baseline-v1.md` (`textContent` the text `read_reference` gives for `baseline-v1`, word for word; `contentMimeType` "text/markdown").
5. **One `migrate` line** in the month's log says what was done; the per-record lines go in groups, as `baseline-v1` ("Writing and the log") says.

With the tools. Read a stored copy with Drive `read_file_content`; to change it, Drive `download_file` gives its `handoff_path` and its `etag`, each page goes in with `set_page_text` on the newest path, and Drive `upload_file_revision` (the copy's file id, that `etag`, the last `handoff_path`) puts the result in its place. To see what the new run gives a page, `page_image` with the new run's `text_path` shows the page beside its marker line and text; `why` shows at once which pages are now `unreadable`. A page that is text in both runs keeps the body the first run gave it, except a form field the PDF marks hidden, which the new run leaves out of `Form fields:`.

## Upgrading an archive to a later version

There is no later version than v1 yet. When one exists, its entry above will list what changed and what a keeper does to an archive to follow it. The way of working is fixed now:

1. Only the archive's keeper upgrades it, and never silently. Propose the upgrade to the operator as one batch: what changes, in how many files, and what stays as it is.
2. After the operator agrees, apply the changes. Originals are not touched: an upgrade changes cards, indexes and the GUIDE, never a document.
3. Change line 3 of the GUIDE last, so that the archive declares the new version only once it follows it. Add the new baseline's text to `_archive/` beside the old one.
4. Write one `migrate` line in the month's log.

Until then an agent that knows a newer version than the GUIDE declares reads and writes by the older rules, and an agent that knows only an older version reads and does not write.
