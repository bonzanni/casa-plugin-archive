# Baseline casa-archive v1

The rules of every archive whose `GUIDE.md` declares `casa-archive v1`. A GUIDE may add to them or replace them, except the four floors: originals are never altered or deleted, retention only lengthens, deletion needs the operator's approval in conversation, and metadata never lives only in platform features. Most rules exist because of how the storage behaves, or because a person must be able to find things by browsing; the reason is given where it is not obvious. Where this text gives the form of a name or a value, a part in curly brackets, such as `{id}`, stands for a value and is written without the brackets; in a date pattern such as `YYYY-MM-DD`, and in `[p.N]`, the capital letters stand for digits.

## Layout

```
Test-Holding-Archive/                one archive per owner (a company, or a person)
  README.md                          for people: start here
  GUIDE.md                           this archive's own rules; line 3 declares the baseline
  INDEX.md                           map of the sections, matters and notes
  _inbox/                            new documents wait here; empty when tidy
  00-Notes/                          notes that agents write from the records
  10-Corporate/                      a section
    INDEX.md                         one row per record in the section
    2019-03-14_akte-van-oprichting_th-3f9a2c.pdf            an original
    _records/
      2019-03-14_akte-van-oprichting_th-3f9a2c.md           its record card
      2019-03-14_akte-van-oprichting_th-3f9a2c.text.md      its text copy
  30-Tax/2025/ ...                   a year folder, where a section is yearly: originals only
  90-Matters/2026-sale-target/       a matter: a deal, dispute or project with a start and an end
    MATTER.md  INDEX.md  _records/  frozen/
  _archive/
    baseline-v1.md                   a copy of this file, so the archive explains itself anywhere
    log/2026-12.md                   the month's log
```

A card and a text copy sit in their section's `_records/` folder, so a person browsing a section sees only documents and an index, and records move with their section. A year folder holds originals only: the section has one `_records/` and one `INDEX.md`, in the section folder, for all its years. Keep the tree shallow, because people browse it: about ten folders at the root, at most three levels below it. A document that belongs in two places has one home and a see-also line in the other section's index, never a second copy. A matter folder has a `MATTER.md` (what the matter is, `open` or `closed`, its dates). A set of files that arrives with its own numbering (a data-room export) goes into the matter's `frozen/` as received and is never renamed; its cards go in the matter's `_records/`.

| Root file | Written by | What it is | Limit |
|---|---|---|---|
| `README.md` | the keeper, for people; dated | Start here: what the archive is, its sections, where paper originals are, whom to contact, how to add a document. Never holds a password | 120 lines |
| `GUIDE.md` | the keeper; every change is proposed to the operator first | The archive's rules: baseline version (line 3), keeper, id prefix, owner, sections, local fields and retention, each deviation with its reason | 150 lines |
| `INDEX.md` | the keeper, when a section, matter or note is added | A map that routes to the sections and nothing more: one row per section, per matter and per note, saying what each holds. No counts and no dates, which would be out of date after every filing | 60 rows |
| `_archive/baseline-v1.md` | copied once, when the archive adopts v1 | This text, word for word | none |
| `_archive/log/YYYY-MM.md` | the keeper | The month's log, one line per event | 16 KB a part |

## The record card

One card per logical document: the signed PDF, its Word source and its text copy are files of one record. The card is the record. When the card and an index disagree, the card is right and the row is rewritten from it.

**Shape.** UTF-8 without a byte-order mark, LF line ends. The card opens with a fenced `yaml` block, the header; then a `# ` title line (the `title`, then `title_en` in brackets), `## Summary`, and `## History`. In the header every value is a double-quoted string and keys are plain (`status: "final"`). A list is written in block style, one `- ` item per line; an empty list is `[]`. This is so that no value is ever read as a number, a date or yes/no, and so that the header survives a person opening the card in Google Docs. It is not YAML frontmatter: Drive shows frontmatter as one garbled heading. Keep the fields in the order of the table, and leave out an optional field you have nothing to put in. Aim for a card under 4 KB so it is always read whole: `check` warns above 4,096 bytes, which is a target and not a limit.

| Field | Needed | Form | Meaning |
|---|---|---|---|
| `id` | yes | `{prefix}-{6 or more hex digits}` | Never changes. The archive's prefix (in the GUIDE: a lowercase letter, then up to seven letters or digits), a hyphen, and the first six hex characters of the original's SHA-256 as Drive `download_file` returned it at filing, one character longer when another record already has that id. Taken from the hash so that no one invents it and the same file always gives the same id. A placeholder for a `missing` record is `{prefix}-x{YYMMDD}{a letter}` (`th-x261215a`) and stays when the document arrives |
| `title` | yes | text | As printed, in the document's own language |
| `title_en` | when `language` is not `en` | text | English gloss of the title; the index shows it in brackets |
| `type` | yes | vocabulary | What kind of document; `other` plus a `type_note` field when nothing fits, never a new value |
| `date` | yes | `YYYY-MM-DD`, `YYYY-MM`, `YYYY` or `unknown` | The date the document took effect: signing, issue or adoption. See "Unknown" below |
| `status` | yes | vocabulary | Where the document stands now |
| `status_as_of` | yes | `YYYY-MM-DD` | The date the status was last set, by whoever set it |
| `language` | yes | ISO 639-1 code (`en`, `nl`) | Language of the original |
| `parties` | recommended | list | Names as the document writes them |
| `entity` | recommended | text | The person or company the record is about |
| `original_held_by` | yes | text | Where the legally authoritative original is: `this file`, `paper: {place}`, `notary: {name}, repertorium {number}`. For a scan of a paper whose place you do not know, `paper: place unknown` |
| `retention` | yes | vocabulary | Retention class. The GUIDE may add classes; `check` warns about one it does not know |
| `retention_start` | when known | date | When the record stopped being current; absent while it is current |
| `valid_from`, `valid_until` | optional | date | Term of a contract, policy or power of attorney |
| `access` | optional | `normal` or `restricted` | `restricted` needs a line in the summary saying why |
| `matter` | optional | matter folder name | The matter the record belongs to |
| `replaces`, `replaced_by`, `related` | optional | lists of ids | Relations by id, never by path, because paths change |
| `part_of` | optional | id | The record this one is a part of |
| `ref` | optional | text | A number people use for it (a data-room or file number); may change |
| `filed`, `filed_by` | yes | `YYYY-MM-DD`; agent name | When it was filed and which agent filed it: your own name. The examples in this file write `keeper` where an agent's name goes, here and in History and log lines |
| `files` | yes | block list; `[]` on a `missing` card | One entry per file. Every entry has a `role` and a `path`, from the archive root to the file's own name; `format` (MIME type), `pages`, `bytes` and `sha256` say more about the file. Unless the status is `missing`, one entry has role `original`, and an `original` has `format`, `bytes` and the full 64-character `sha256`. A `text` entry has `text_status` |
| local fields | as the GUIDE says | text | For example `notice_period`, `governing_law`, `tax_year` |

| Vocabulary | Values |
|---|---|
| `type` | `deed` (notariële akte), `articles` (statuten), `register` (register, such as an aandeelhoudersregister), `registry-extract` (uittreksel), `resolution` (besluit), `minutes` (notulen), `annual-accounts` (jaarrekening), `filing-receipt` (deponerings- of indieningsbewijs), `tax-return` (aangifte), `tax-assessment` (aanslag), `contract` (overeenkomst), `amendment` (wijziging, allonge), `power-of-attorney` (volmacht), `will` (testament), `marital-agreement` (huwelijkse voorwaarden), `civil-record` (akte burgerlijke stand, identity document), `policy` (polis), `statement` (afschrift, overzicht), `invoice` (factuur), `correspondence` (brief, e-mail), `advice` (advice received), `report` (rapport, taxatie), `decision` (beschikking, vonnis), `other` |
| `status` | `draft`, `final`, `superseded` (a later document replaced it: fill `replaced_by`), `withdrawn`, `missing` (the archive expects this document and does not hold it as a file) |
| `files.role` | `original`, `signed-copy`, `source` (the editable file a PDF was made from), `translation`, `text` (the text copy), `attachment` |
| `text_status` | `text-layer`, `scan`, `partial`: the three states of a page-marked text copy (see "The text copy"). `none`: there is no page-marked text, so nothing can be cited by page |
| `retention` | `permanent` (deeds, wills, marital agreements), `entity-life` (articles, registers, resolutions: as long as the company exists), `admin-7y` (business administration: seven years after it stops being current), `realestate-10y` (real-estate records: ten years), `private-5y` (a person's papers: five years, a habit and not a duty), `review` (not decided yet). A filing aid, not legal advice |
| History and log verbs | `file`, `edit`, `supersede`, `move`, `rename`, `text`, `trash`, `restore`, `lint`, `migrate`, `guide` |

**Summary.** 60 to 150 words in English, opening with the facts that tell this document from its siblings (who, what, date, amount, status) and giving the page for each. Keep the document's key terms in its own language in quotes ("volmacht"), so that a search in either language finds the card. A `## Key terms` list may follow where the type has them (a contract's term, notice period and governing law). A document longer than 20 pages also gets a `## Section map` table (`| Clause | Heading | Page |`) of its top-level clauses only, so a reader can go straight to the page.

**The `Reading:` line.** Whenever a page was not plain text from the PDF, or the filer was unsure of anything, the summary ends with a line that starts `Reading:` and says so in words: which pages were read from a scan, and each doubt, concretely: "p.3 is faint; the amount reads 12,500 but could be 12,900", "a stamp on p.1 is partly cut off", "the date is estimated from the postmark". This line is how doubt reaches the next reader. Nothing else records it: no field lists what is certain, and nobody signs a reading off.

**Unknown.** "unknown" is allowed; invention is not. A document that carries no date gets the best date its content supports (a year alone is a valid date), and the `Reading:` line says that it is estimated and from what. If nothing supports even a year, `date` is `"unknown"`. Do not ask the operator for this. On a `missing` card `title`, `date` and `language` may be `"unknown"`.

**History.** One line per event, newest last: `- 2026-12-14 | keeper | supersede | replaced by th-77d210 (amended articles)`. It is the record of what happened to this record. A person may edit a card and what they wrote stands; nobody tries to detect or attribute edits from Drive's timestamps.

<!-- card-example -->
````
```yaml
id: "th-91be07"
title: "Share Purchase Agreement relating to Target B.V."
type: "contract"
date: "2026-06-30"
status: "final"
status_as_of: "2026-12-14"
language: "en"
parties:
  - "Test Holding B.V."
  - "Buyer Ltd"
entity: "Test Holding B.V."
original_held_by: "this file"
retention: "review"
filed: "2026-12-14"
filed_by: "keeper"
files:
  - role: "original"
    path: "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.pdf"
    format: "application/pdf"
    pages: "12"
    bytes: "48213"
    sha256: "91be074c2d8e1f0a9b4c2d8e1f0a9b4c2d8e1f0a9b4c2d8e1f0a9b4c2d8e1f0a"
  - role: "text"
    path: "50-Contracts/_records/2026-06-30_share-purchase-agreement_th-91be07.text.md"
    text_status: "scan"
```

# Share Purchase Agreement relating to Target B.V.

## Summary

Sale of all shares in Target B.V. by Test Holding B.V. (seller) to Buyer Ltd (buyer), signed on 30 June 2026 (p.1). Purchase price EUR 1,000,000, payable at completion (clause 3, p.3). Completion is conditional on merger clearance (clause 4, p.4). The seller's warranties run for 24 months from completion (clause 7, p.8). Dutch law governs ("Nederlands recht") and the Amsterdam court has jurisdiction (clause 12, p.11).

Reading: pp.1-11 are text from the PDF. p.12, the signature page, was read from a scan: the handwritten date beside Buyer Ltd's signature is faint; it reads 30 June 2026 and the day could be 20.

## History

- 2026-12-14 | keeper | file | filed from _inbox
```
````

## Names

An original is named `{date}_{slug}_{id}.{extension}`, as in `2019-03-14_akte-van-oprichting_th-3f9a2c.pdf`. `{date}` is the card's `date` as `YYYY-MM-DD`: `00` stands for a month or day the date does not give (`2019-00-00`), so names still sort, and `undated` stands in when the date is `unknown` (`undated_{slug}_{id}.pdf`). A `missing` card whose date is `unknown` uses its `filed` date. The slug is at most 40 characters of `a-z`, `0-9` and `-`, in the document's own words folded to plain letters (`akte-van-oprichting`), because those are the words its professionals use. Every other file of the record starts with the original's base name: `.md` for the card, `.text.md` for the text copy, `.en.pdf` for a translation. The id in every name is what lets a name search find a record wherever a person has dragged it.

Section folders are `NN-Name-With-Hyphens`; year folders are four digits. A name is unique in its folder even when capitals are ignored, has none of `< > : " / \ | ? *`, and no space or dot at either end. A path from the archive root is at most 150 characters. These satisfy Drive, Dropbox, Windows and macOS together, so the archive can move. A Google Doc or Sheet never becomes a record: export it to PDF first, and create files with `convertToGoogleType` off. Names inside `frozen/` are exempt.

## The text copy

Every PDF gets a text copy: its full text in its own language, never translated or summarised. It is what makes a clause citable by page, and the only way to read a PDF past page 80, where Google's own reading stops. `pdf_to_text` makes it and `set_page_text` changes it; nobody edits one by hand. Other kinds of file (Word, spreadsheets, photos) get no text copy in v1: their entry in the card carries `text_status: "none"`. A text dump inherited from a legacy archive is not a text copy either: it has no page marks, and is listed with `text_status: "none"` too (`migrate-legacy` says when one is kept).

It opens with a fenced `yaml` header (`id`, `source` (the original's path when the copy was filed; after a move, the card's path is the current one), `source_sha256`, `total_pages`, `text_status`, `converter`, `made`). Then, for each page, a marker line, a blank line and the page's text. A page is in one of three states:

- `[p.N]`: the text was taken from the PDF itself.
- `[p.N | scan]`: the page is an image, and its text is a reading of that image: yours, made with `page_image`, or a scanner's hidden text layer that you compared with the image. It can be misread.
- `[p.N | unreadable]`: the page has not been read: its text is empty or incomplete. `pdf_to_text` marks every page it finds no text on this way; it stays so only if you could not read the image either.

`N` counts pages from 1, as a PDF viewer does, and is the number to cite, also where the page itself prints another number (`iv`, `A-3`). What a form's fields hold is listed under `Form fields:` in the page's text, as far as the PDF gives it as text; a page with a form field is always in `look_at`, because some choices show only on the page. So is a page with a mark or note added to it (a pen cross, a highlight), because a drawn mark is not in the text, and a page the PDF stores rotated, whose text comes without its layout, so that a table on it can read out of order. `look_at` is a hint, not a complete list: a page not on it can still show something its text lacks, such as a mark drawn into the page itself. A line of the document's own text that looks like a marker is stored with a backslash in front (`\[p.3]`): it is text, not a page break. The copy's `text_status` follows from its pages: `partial` when at least one page is unreadable, otherwise `scan` when at least one page was read from an image, otherwise `text-layer`.

## Indexes

A section's `INDEX.md` is a view of its cards: there to route a reader to the right card, and rebuilt from the cards whenever the two differ. Its first line is a title, `# {folder name}`, with the section's name in the owner's language after a `·` where the GUIDE gives one. Then the line `Generated from _records/ · as of YYYY-MM-DD · N records · baseline v1`: the day the index was last rebuilt from its cards, at tidy-up, and the number of rows it then had. Then the table, opened by exactly this header row:

`| ID | Date | Title | Type | Status | Parties | File |`

A long section may put a `## {year}` heading above a table per year, each with the same header row. Every row comes from `index_row`, never from hand, so a row always says what its card says: the title with `title_en` in brackets, the parties joined by `; `, the original's file name, and for a `missing` record `missing: ` and where the original is. A see-also entry is a plain line outside the table that starts `→ {id}`, for a record whose home is another section.

A filing costs one edit: the new row goes directly after the table's last row (`edit_text_file` with `old_text` that row and `new_text` that row, a line break and the new row; in a table with no rows yet, do the same with the separator line under the header, `|---|---|…|`; a new year's heading and table go after the file's last row in the same way). It touches nothing else. One exception: a document that completes a `missing` card adds no row, because that card's new row takes the place of its `missing` row. Tidy-up puts the rows in date order, oldest first, and brings the generated line up to date, so between tidy-ups N may be lower than the number of rows.

An index holds at most 150 rows (see-also lines included) and 20,000 bytes. Drive returns a text file in parts of about 23 KB and gives no etag for a file read in parts, so below this size every index is read whole, with the etag a safe edit needs. A section always has one `_records/` and one `INDEX.md`. When its index reaches either limit, the section itself is split into two sections, for example by period. That changes the archive's layout, so the keeper proposes it to the operator like any change to the GUIDE, and then carries it out as one batch: the documents of the new section move to it with their cards and text copies, the paths in those cards are updated, both indexes are rebuilt with `index_row`, and the GUIDE and the root `INDEX.md` list the new section.

<!-- index-example -->
````
# 50-Contracts · Contracten

Generated from _records/ · as of 2026-12-15 · 3 records · baseline v1

| ID | Date | Title | Type | Status | Parties | File |
|---|---|---|---|---|---|---|
| th-x261215a | 2024-03-01 | Huurovereenkomst kantoor (Office lease) | contract | missing | Test Holding B.V.; Landlord B.V. | missing: paper: office safe |
| th-4a07c2 | 2026-02-11 | Non-disclosure agreement | contract | final | Test Holding B.V.; Buyer Ltd | 2026-02-11_non-disclosure-agreement_th-4a07c2.pdf |
| th-91be07 | 2026-06-30 | Share Purchase Agreement relating to Target B.V. | contract | final | Test Holding B.V.; Buyer Ltd | 2026-06-30_share-purchase-agreement_th-91be07.pdf |

→ th-5d02aa Shareholders' resolution approving the sale (2026-06-28), kept in 10-Corporate
````

## Writing and the log

Write in this order: the original (moved into its section and locked), the text copy, the card, the index row, the log line. Each step leaves something a later look can see, so an interrupted filing shows how far it got: an original in a section without a card is unfinished, and the card, which is the record, is only written once what it points to exists. Change an existing file only with the `etag` from the read your change was based on. If Drive refuses the etag as stale, someone else wrote in between: read again and re-apply your change; never force it. Before you create a file, search for its name, so that a retry cannot leave two.

`_archive/log/YYYY-MM.md` has one line per event in the archive (a filing, a move, a GUIDE change, a tidy-up, a migration): `- 2026-12-14T10:40 | keeper | file | th-91be07 | filed from _inbox to 50-Contracts` (when, who, verb, id or `—`, what). Start a new part (`2026-12-2.md`) before a part passes 16 KB, for the same reason as the index limit: the log is then always read whole and appended to with its etag. A log line lost to a race can be rebuilt from the cards' histories; the History on each card is the authority.

## Notes

`00-Notes/` holds what agents write from the records: key facts, obligations, a timeline. A note's header gives `kind`, `as_of`, `status` (`current` or `superseded`), `sources` (ids), `author` and `review_by`, and every factual sentence ends with a citation, `(th-91be07 p.4 clause 4)`. Keep one note per fact that can change. A note is a view: the records it cites are the authority. A memo received from outside is a record with a card; a memo an agent writes is a note.

## Tidy-up

The keeper's upkeep, kept to facts that can be looked up. List, then finish or report each:

- unfinished filings: an original in a section with no card;
- orphans: a card or text copy whose original is not there (search for the id in file names before you call it lost);
- two records with one id, or two cards with the same original `sha256`;
- originals that are not locked, and anything left in `_inbox/`;
- cards or indexes on which `check` reports a problem;
- indexes: rows that differ from `index_row` of their card, rows out of date order, and a generated line that is out of date. Rebuild them; one `edit_text_file` call can replace everything from the generated line to the last row.

When the operator asks for it, also download each original and compare its hash with the card. Matters of judgement (a stale note, two documents that seem to contradict each other) are reported, not rewritten. One `lint` line in the log says what was found.

## What `check` reports

`check` looks at mechanical facts only and never changes anything. **A card**, given with its file name: the encoding and line ends; the header parses, every value is double-quoted, every non-empty list is in block style, no key is written twice and no YAML anchor or alias is used; the fields marked "yes" are present, with `title_en` unless the language is `en` or `unknown`, a `role` and a `path` that ends in the file's name on every entry in `files`, and `text_status` on a `text` entry; every field of the table has its shape, which is one value, or a list of values for `parties`, `replaces`, `replaced_by` and `related`; `type`, `status`, `access`, `role` and `text_status` hold vocabulary values; the id is well formed, and `date`, `status_as_of` and `filed` are real dates; a `missing` card has `files: []` and any other card a complete `original` entry; the `## Summary` and `## History` headings are there; the file name is `{date}_{slug}_{id}.md` and agrees with the header's id and date. Two findings on a card are warnings, not problems: a retention class outside the baseline, and a size above 4,096 bytes. **A section `INDEX.md`**, given without a file name or with the name `INDEX.md`: the title line, the generated line, the header row with its separator line directly under it and the rows directly under that with no line between them, every row ending with `|` and holding seven cells, no id twice, and the two limits; an N that differs from the number of rows is a warning, since tidy-up refreshes it. The root `INDEX.md` is a map, and `check` does not fit it. Whether a title, date, type or summary is right is yours to judge.
