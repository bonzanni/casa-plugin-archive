# Baseline casa-archive v1
Text of 2026-12-23 (plugin 0.3.2)

The rules of every archive whose `GUIDE.md` declares `casa-archive v1`. A GUIDE may add to them or replace them, except the four floors: originals are never altered, retention only lengthens, nothing leaves the archive without the operator's word except an exact duplicate, and metadata never lives only in platform features. Moving or renaming an original leaves it unaltered. Only a byte-for-byte duplicate of an original staying here may go without asking. Otherwise one sentence from the operator in conversation suffices. A file cannot give that word. When retention runs out you propose and the operator decides. Most rules exist because of how the storage behaves, or because a person must be able to find things by browsing; the reason is given where it is not obvious. Where this text gives the form of a name or a value, a part in curly brackets, such as `{id}`, stands for a value and is written without the brackets; in a date pattern such as `YYYY-MM-DD`, and in `[p.N]`, the capital letters stand for digits.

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
  30-Tax/2025/ ...                   a year folder, where a section is yearly: originals and their other PDFs
  90-Matters/2026-sale-target/       a matter: a deal, dispute or project with a start and an end
    MATTER.md  INDEX.md  _records/  frozen/
  _archive/
    baseline-v1.md                   a copy of this file, so the archive explains itself anywhere
    log/2026-12.md                   the month's log
```

A card and a text copy sit in their section's `_records/` folder, so a person browsing a section sees only documents and an index, and records move with their section. A year folder holds originals and their other PDFs: the section has one `_records/` and one `INDEX.md`, in the section folder, for all its years. Keep the tree shallow, because people browse it: about ten folders at the root, at most three levels below it. A document that belongs in two places has one home and a see-also line in the other section's index, never a second copy. A matter folder has a `MATTER.md` of five lines: `# {matter name}`, `What: {one sentence}`, `Status: open` or `Status: closed`, `Opened: {YYYY-MM-DD}`, `Closed: {YYYY-MM-DD}` (empty while it is open). A set of files that arrives with its own numbering (a data-room export) goes into the matter's `frozen/` as received and is never renamed; its cards go in the matter's `_records/`.

| Root file | Written by | What it is | Limit |
|---|---|---|---|
| `README.md` | the keeper, for people; dated | Start here: what the archive is, its sections, where paper originals are, whom to contact, how to add a document. Never holds a password | 120 lines |
| `GUIDE.md` | the keeper; every change is proposed to the operator first | The archive's rules: baseline version (line 3), keeper, id prefix, owner, sections, local fields and retention, each deviation with its reason | 150 lines |
| `INDEX.md` | the keeper, when a section, matter or note is added | A map that routes to the sections and nothing more: one row per section, per matter and per note, saying what each holds. No counts and no dates, which would be out of date after every filing | 60 rows |
| `_archive/baseline-v1.md` | the keeper: copied when the archive adopts v1, and again when the plugin's text carries a later date (`changelog` says how) | The plugin's file of this text, byte for byte: uploaded from the file `read_reference` hands over (`as_file`), never typed. Its second line dates it; a copy without that line is the first text, of 2026-12-15 | none |
| `_archive/log/YYYY-MM.md` | the keeper | The month's log, one line per event | 16 KB a part |

**A search for the archive's own files names the archive.** A record's id, its file names and its hash are not unique across archives: two archives with the same prefix give the same document the same id. So every Drive `search_files` that looks for a card, a text copy or an original of this archive ends with `and '{root id}' in ancestors` (the id of the archive's root folder; `ancestors` covers every folder under it), is made with `orderBy` "modifiedTime desc" (the order in which Drive gives further pages), and has every `nextPageToken` followed. What such a search does not return, although a card or an index names it, is missing, not absent: Drive's search leaves some files out. What such a search finds is this archive's only where it belongs to it. A card belongs where its id starts with this archive's prefix and a hyphen and it does not lie under another archive's root: a folder under this one whose `GUIDE.md` declares a baseline on its third line. Any other file belongs through the card of this archive that lists it, wherever it lies. A file that no card lists belongs through this archive's id in its name or, for a text copy, in its header; an original kept in a `frozen/` folder under the name it came with, through such a text copy that names it as its source; none of them where it lies under another archive's root. What does not belong lies here by mistake: it is no answer, no duplicate and no filing to finish; leave it where it is and tell the operator where it sits. A file in a section that no card lists and that does not belong by these rules is not a filing to finish either: tell the operator it is there. Tidy-up looks for another archive's `GUIDE.md` under the root. A single record of another archive that has this prefix (a retired archive's prefix can be given again, and where no register keeps them apart two archives can choose the same one), dragged in on its own, cannot be told from this archive's. The one search that goes wider is the second of "Shared documents" below.

## The record card

One card per logical document: the signed PDF, its Word source and its text copy are files of one record. The card is the record. When the card and an index disagree, the card is right and the row is rewritten from it. The current original's text is the record's text.

**Shape.** UTF-8 without a byte-order mark, LF line ends. The card opens with a fenced `yaml` block, the header; then a `# ` title line (the `title`, then `title_en` in brackets), `## Summary`, and `## History`. In the header every value is a double-quoted string and keys are plain (`status: "final"`). A list is written in block style, one `- ` item per line; an empty list is `[]`. This is so that no value is ever read as a number, a date or yes/no, and so that the header survives a person opening the card in Google Docs. It is not YAML frontmatter: Drive shows frontmatter as one garbled heading. Keep the fields in the order of the table, and leave out an optional field you have nothing to put in. Aim for a card under 4 KB without its History, so it is always read whole: `check` warns above 4,096 bytes counted without the `## History` section, which is a target and not a limit. History is never traded against content: a card that grows by its History is fine, and no keeper shortens a Summary to record a correction.

| Field | Needed | Form | Meaning |
|---|---|---|---|
| `id` | yes | `{prefix}-{6 or more hex digits}` | Never changes. The archive's prefix (in the GUIDE: a lowercase letter, then up to seven letters or digits), a hyphen, and the first six hex characters of the first filed original's SHA-256, one character longer when another record already has that id. A fuller signed original changes the hash, never the id. A placeholder for a `missing` record is `{prefix}-x{YYMMDD}{a letter}` (`th-x261215a`) and stays when the document arrives |
| `title` | yes | text | As printed, in the document's own language |
| `title_en` | when `language` is not `en` | text | English gloss of the title; the index shows it in brackets. Where two records carry one printed title (two copies of a letter, a draft and its revision), `title_en` adds a qualifier that tells them apart (`Office lease, draft`), in an English document too |
| `type` | yes | vocabulary | What kind of document; `other` plus a `type_note` field when nothing fits, never a new value |
| `date` | yes | `YYYY-MM-DD`, `YYYY-MM`, `YYYY` or `unknown` | The day the document was signed, issued or adopted, as its own date line gives it; where that line gives more than one date (parties signing on different days), the last one, and the `Reading:` line says so. A separately stated effective date goes in `valid_from`, never here. See "Unknown" and "What a card may say" below |
| `status` | yes | vocabulary | Where the document stands now |
| `status_as_of` | yes | `YYYY-MM-DD` | The date the status was last set, by whoever set it |
| `language` | yes | ISO 639-1 code (`en`, `nl`) | Language of the original |
| `parties` | recommended | list | Names as the document writes them |
| `entity` | recommended | text | The person or company the record is about |
| `original_held_by` | yes | text | Where the legally authoritative original is: `this file`, `paper: {place}`, `notary: {name}, repertorium {number}`. For a scan of a paper whose place you do not know, `paper: place unknown` |
| `retention` | yes | vocabulary | Retention class. The GUIDE may add classes; `check` warns about one it does not know |
| `retention_start` | when known | date | When the record stopped being current; absent while it is current. For a superseded record, the day it was superseded |
| `valid_from`, `valid_until` | optional | date | Term of a contract, policy or power of attorney |
| `access` | optional | `normal` or `restricted` | `restricted` needs one short sentence in the Summary saying why: what the page shows, by kind, never the value. The GUIDE's rule says when a record is restricted; a GUIDE without one goes by the default in `guide-template` |
| `matter` | optional | matter folder name | The matter the record belongs to |
| `replaces`, `replaced_by`, `related` | optional | lists of ids | Relations by id, never by path, because paths change |
| `part_of` | optional | id | The record this one is a part of |
| `ref` | optional | text | A number people use for it (a data-room or file number); may change |
| `filed`, `filed_by` | yes | `YYYY-MM-DD`; agent role | When it was filed and which agent filed it: your role as your platform names it, which never changes, not the name you go by, which may. Cards filed earlier under a name stay as they are. The examples in this file write `specialist:law`, an invented keeper's role, here and in History and log lines |
| `files` | yes | block list; `[]` on a `missing` card | One entry per file. Every entry has a `role` and a `path`, from the archive root to the file's own name; `format` (MIME type), `pages`, `bytes` and `sha256` say more about the file. Unless the status is `missing`, exactly one entry has role `original`. Each `original` and `partly-signed` entry needs `format`, `bytes` and the full 64-character `sha256`. A `text` entry has `text_status`. Its page-marked copy belongs to the PDF whose hash is the header's `source_sha256` |
| local fields | as the GUIDE says | text | For example `notice_period`, `governing_law`, `tax_year` |

| Vocabulary | Values |
|---|---|
| `type` | `deed` (notariële akte), `articles` (statuten), `register` (register, such as an aandeelhoudersregister), `registry-extract` (uittreksel), `resolution` (besluit), `minutes` (notulen), `annual-accounts` (jaarrekening), `filing-receipt` (deponerings- of indieningsbewijs), `tax-return` (aangifte), `tax-assessment` (aanslag), `contract` (overeenkomst), `amendment` (wijziging, allonge), `power-of-attorney` (volmacht), `will` (testament), `marital-agreement` (huwelijkse voorwaarden), `civil-record` (akte burgerlijke stand, identity document), `policy` (polis), `statement` (afschrift, overzicht), `invoice` (factuur), `correspondence` (brief, e-mail), `advice` (advice received), `report` (rapport, taxatie), `decision` (beschikking, vonnis), `other` |
| `status` | `draft`, `final`, `superseded` (a later document replaced it: `replaced_by` gives the successor's id where the successor is a record, held or expected; where it cannot be named, `replaced_by` is left out and the Summary says what is known), `withdrawn`, `missing` (the archive expects this document and does not hold it as a file; one card per expected paper) |
| `files.role` | `original`, `partly-signed` (a partly signed stage other than the original), `signed-copy` (old cards only, never for new filings), `source` (the editable file a PDF was made from), `translation`, `text` (the text copy, or a kept legacy dump), `attachment` |
| `text_status` | `text-layer`, `scan`, `partial`: the three states of a page-marked text copy (see "The text copy"). `none`: there is no page-marked text, so nothing can be cited by page |
| `retention` | `permanent` (deeds, wills, marital agreements), `entity-life` (articles, registers, resolutions: as long as the company exists), `admin-7y` (business administration: seven years after it stops being current), `realestate-10y` (real-estate records: ten years), `private-5y` (a person's papers: five years, a habit and not a duty), `review` (it belongs here. How long to keep it is still open). A filing aid, not legal advice |
| History and log verbs | `file`, `edit`, `supersede`, `move`, `rename`, `text`, `trash`, `restore`, `lint`, `migrate`, `guide` |

Use a known retention class wherever one fits. Never file on `review` if belonging is in doubt. If only the term is unclear, file on `review` and propose a term in the same reply. Keep the document until the operator answers. Then change the class with a History line and a log line. A guessed term could never be shortened.

**Summary.** 40 to 150 words in English, by the rules of "What a card may say" below, opening with the facts that tell this document from its siblings (who, what, date, amount, status) and giving the page for each. Keep the document's key terms in its own language in quotes ("volmacht"), so that a search in either language finds the card. A `## Key terms` list may follow where the type has them (a contract's term, notice period and governing law). A document longer than 20 pages also gets a `## Section map` table (`| Clause | Heading | Page |`) of its top-level clauses only, so a reader can go straight to the page. A map is fine-grained enough when it leads to the right page: where a full one would take the card past 4,096 bytes, give a range of clauses a row (`| 1-6 | Definitions and the sale | 2-7 |`).

**The `Reading:` line.** Whenever a page was not plain text from the PDF, or the filer was unsure of anything, the summary ends with a line that starts `Reading:` and says so in words: which pages were read from their image, and each doubt, concretely: "p.3 is faint; the amount reads 12,500 but could be 12,900", "a stamp on p.1 is partly cut off", "the date is estimated from the postmark". This line is how doubt reaches the next reader. Nothing else records it: no field lists what is certain, and nobody signs a reading off.

**Unknown.** "unknown" is allowed; invention is not. A document whose date line is blank or missing (accounts sent for signature, minutes with an empty date) gets the best date the document itself supports, not the day it was received; a year alone is a valid date. Where only something that came with it gives a date (a postmark, a covering e-mail), use that and name it. Either way the `Reading:` line says that the date is estimated and from what. If nothing supports even a year, `date` is `"unknown"`. Do not ask the operator for this. On a `missing` card `title`, `date` and `language` may be `"unknown"`.

**History.** One line per event, newest last: `- 2026-12-14 | specialist:law | supersede | replaced by th-77d210 (amended articles)`. It is the record of what happened to this record. A record that came by e-mail says so without the address: `filed from an e-mail attachment sent by the notary`. A person may edit a card and what they wrote stands; nobody tries to detect or attribute edits from Drive's timestamps.

### What a card may say

A card is a finding aid; the document is the authority. These rules apply when you write a card (the skill's Filing, steps 2 and 4) and when you read it again before the operator is told (step 5). Where a rule needs the page image and the original is not a PDF you can open with `page_image` (a photo, a Word file, an original too large to download), the card says how the document was read instead.

1. **Signatures come from the page image.** Say who signed only after `page_image` on the signature pages, and say what they show: which blocks, handwritten or an e-signature stamp and in whose name, empty blocks, anything odd. A typed date or name in a form field is not handwriting; a drawn image without a provider's stamp is not an e-signature service. Otherwise the card says "signatures not checked against the page". A status that rests on signing (`final` for a contract) follows the same rule.
2. **Parties come from the parties clause and the signature blocks**, not the cover or the file name. With many: the principal ones and "and N others (p.X)".
3. **The date is the day the document was signed, issued or adopted, as its own date line gives it** (the `date` field above). An effective date stated separately goes in `valid_from`; where the date line gives more than one date, `date` is the last one and the `Reading:` line says so.
4. **Operative terms, with article and page; no interpretation.** The Summary says what the document is and does in the document's terms: for a share deed the numbers, ranges and price per subscriber; for a loan the amount, interest, term and any conversion terms. No sentence about legal effect or a relationship the document does not state in those terms.
5. **A number is written with the page in front of you.** A page, article or clause number or a figure goes on the card only where you have it at that place in the document. A dense page gets the complete list or a count with its kind ("41 share numbers, pp.3-4"), never a partial list.
6. **What comes from outside the document is marked** ("from the covering e-mail", "from the file name"), never written as if the document said it.
7. **`superseded` and its successor.** Where the successor is a record, held or expected (a `missing` card for a paper that can be named), `replaced_by` gives its id. Where a document is known to be replaced and the successor cannot be named, `replaced_by` is left out, no placeholder card is made, and the Summary says what is known.
8. **"Not held" goes stale.** After a filing, cards and notes that say a paper is not in the archive are checked against what was just added, and brought up to date (each with a History line).
9. **A filing ends with a re-read.** Before the operator is told, the card is read once more against the page images, not the text copy it was written from: signatures, parties, date, every figure on it. What differs is corrected where it stands, before the operator is told. On the card: one exact piece at a time, with a History line, and its index row made again where a value the row shows changed. In the text copy, where a page's text was misread: Drive `download_file` gives the stored copy's `handoff_path` and `etag`, `set_page_text` writes the page, `upload_file_revision` (the copy's file id, that `etag`, the new `handoff_path`) puts it in place, and the card follows: its `Reading:` line, and the text entry's `text_status` as the last `set_page_text` returned it (where that entry records the copy's `bytes` or `sha256`, take them from Drive `download_file` on the new revision, or take them out). A corrected `date` changes everything the filing took from it. Plan a `rename` as in “Writing and the log”. Rename the card and every listed file, including every stage and text copy, with Drive `update_file`. Unlock each locked file with `readOnly` false and lock it again afterwards. If the filing year changes by the GUIDE's rule, move the original and the other PDFs to that year's folder where the section has year folders (`parentId`). In one edit correct the date and paths on the card. Its row moves to that year's table where the index has year tables; otherwise the row is replaced where it stands. Fix references, log the change and close it with `done:`.

**Shared documents.** A document two owners signed or received is filed in each owner's archive, as a record of each. Drive `search_files` finds the records that hold the same bytes, by the original's full hash, in two searches, each with `orderBy` "modifiedTime desc" and every `nextPageToken` followed to the last page. The first is limited to this archive: `fullText contains '{sha256}' and '{root id}' in ancestors`, with the id of the archive's root folder; `ancestors` covers every folder under it, however deep. A hit is a card, or a record's text copy (a `.text.md` file: its header holds the same hash as `source_sha256`), whose card is in the same `_records/` folder. Go by the card: open it and see that an entry of its `files` holds the hash (for a PDF entry that records no hash, such as a translation, the `sha256` Drive `download_file` returns for that file). A card the first search leads to is a duplicate that stops the filing where it belongs to this archive ("A search for the archive's own files names the archive", above); another archive's card counts as found by the second search only. A text copy with no card is no record. Where it belongs to this archive ("Layout"), it is a filing that was interrupted where its original belongs too and is in its section, which you finish, and an orphan where it is not, which you report; in another archive it counts as no card found. The second, `fullText contains '{sha256}'` alone, covers everything you can reach. A card it leads to that the first did not is a card somewhere else. It is a sister archive's when the limited search with that archive's root id gives it; an id prefix does not show which archive, since two can have chosen the same one. A hit in a sister archive is the same document there: file it here too. A hit you cannot place in any archive is reported to the operator, not treated as a sister's (Drive can take a short time to list a file under a folder it was just moved into). Only after this search does the Summary say where else the document is, in one of two sentences, as written: `Shared: the same file is record {id} in the archive {name}.` or, where the other owner is a party and the search found no card, `Shared: {archive}'s owner is a party; no card with the same bytes was found in its archive (searched {date}).` An archive's name is the one its GUIDE's first line gives. The second sentence claims no more than a search can show: Drive leaves some files out of search results.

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
retention: "admin-7y"
filed: "2026-12-14"
filed_by: "specialist:law"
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

Sale of all 18,000 shares in Target B.V., numbered 1 to 18,000, by Test Holding B.V. (seller) to Buyer Ltd (buyer) (clause 2, p.2), for EUR 1,000,000 payable at completion (clause 3.1, p.3). Completion is conditional on merger clearance (clause 4.1, p.4). The seller's warranties run for 24 months from completion (clause 7.2, p.8). Dutch law governs ("Nederlands recht"), with the Amsterdam court (clause 12, p.11). On the signature page (p.12): both blocks signed by hand, for the seller by A. de Vries, director, dated 29 June 2026, and for the buyer by J. Smith, dated 30 June 2026. Sent by the buyer's counsel (from the covering e-mail).

Reading: pp.1-11 are text from the PDF. p.12 was read from its image: the seller's handwritten date is faint and could be 28 June. The card's date is the later signing date.

## History

- 2026-12-14 | specialist:law | file | filed from an e-mail attachment sent by the buyer's counsel
```
````

## Names

An original is named `{date}_{slug}_{id}.{extension}`, as in `2019-03-14_akte-van-oprichting_th-3f9a2c.pdf`. `{date}` is the card's `date` as `YYYY-MM-DD`: `00` stands for a month or day the date does not give (`2019-00-00`), so names still sort, and `undated` stands in when the date is `unknown` (`undated_{slug}_{id}.pdf`). A `missing` card whose date is `unknown` uses its `filed` date. The slug is at most 40 characters of `a-z`, `0-9` and `-`, in the document's own words folded to plain letters (`akte-van-oprichting`), because those are the words its professionals use. Every other file of the record starts with the original's base name: `.md` for the card, `.text.md` for the text copy, `.dump.md` for a kept legacy dump, `.en.pdf` for a translation. The id in every name is what lets a name search find a record wherever a person has dragged it.

With `{base}` the original's name without its extension, stages in the order they join are `{base}.partly-signed.pdf`, `{base}.partly-signed-2.pdf`, `{base}.partly-signed-3.pdf` and so on. Replace `.pdf` with `.text.md` for each text copy (`{base}.partly-signed.text.md`, `{base}.partly-signed-2.text.md`). Never change or reuse a number. Every file follows a new `{base}`.

Section folders are `NN-Name-With-Hyphens` (the halves of a split section `NNa-` and `NNb-`, see "Indexes"); year folders are four digits. A name is unique in its folder even when capitals are ignored, has none of `< > : " / \ | ? *`, and no space or dot at either end. A path from the archive root is at most 150 characters. These satisfy Drive, Dropbox, Windows and macOS together, so the archive can move. A Google Doc or Sheet never becomes a record: export it to PDF first, and create files with `convertToGoogleType` off. Names inside `frozen/` are exempt.

## The text copy

Every PDF gets a text copy: its full text in its own language, never translated or summarised. It is what makes a clause citable by page, and the only way to read a PDF past page 80, where Google's own reading stops. `pdf_to_text` makes it and `set_page_text` changes it; nobody edits one by hand. A heading set with wide letter spacing can come out as single letters (`S H A R E`), so search for one of its words spelled that way. Other kinds of file (Word, spreadsheets, photos) get no text copy in v1: their entry in the card carries `text_status: "none"`. A text dump inherited from a legacy archive is not a text copy either: it has no page marks, and is listed with `text_status: "none"` too and named `{base}.dump.md` (`migrate-legacy` says when one is kept). A text copy is read through Drive once it is uploaded, or a page at a time beside its image with `page_image`: both work everywhere. Where your platform allows it (on Casa, 0.397.5 or later and a role that grants `Read`), your own file tool can also open it at the `text_path` the tool returned.

Two rules hold for every page:

- **A text copy never holds a machine's reading of a page image**: not a scanner's text layer, not OCR taken over from an older archive, not Drive's reading of a PDF. A page that is an image is read by an agent from `page_image`, every figure twice, the second time in a half of the page (`part` "top" or "bottom", usually at a higher resolution).
- **The image is the authority, also on a text page.** A PDF's text can hold words the page does not show (text under a white box or a stamp, text painted in the background colour, a signing tool's hidden placeholder) and can lack words it shows (words inside a picture, a mark drawn on the page). The converter does not detect all of this. A page on `look_at` is looked at; where its text has words the image lacks, or lacks words the image has, the keeper writes the page as the image shows it, state `scan`. A page that shows a table or words as an image is written out whole in the same way.

Same bytes, same text: where two records hold the same file (the same `sha256`), the page text read from the image for one may be taken over for the other, and the `Reading:` line names the record it came from.

It opens with a fenced `yaml` header (`id`, `source` (the original's path when the copy was filed; after a move, the card's path is the current one), `source_sha256`, `total_pages`, `text_status`, `converter`, `made`). Then, for each page, a marker line, a blank line and the page's text. A page is in one of three states:

- `[p.N]`: the text was taken from the PDF itself by `pdf_to_text`.
- `[p.N | scan]`: an agent read the page from its image with `page_image` and wrote it with `set_page_text`. It means nothing else, and it can be misread. `pdf_to_text` never gives this state.
- `[p.N | unreadable]`: the page has not been read: its text is empty or incomplete. `pdf_to_text` gives it to a page with no text; to a page whose text may be a machine's reading (any hidden glyph, with or without a picture on the page, or at least half the glyphs under an image drawn after them), keeping none of that text; and to a page mostly covered by images with fewer than 200 characters of text, keeping those few words, which are not the whole page. Such a page is read from its image and written, state `scan`. It stays `unreadable` only if you could not read the image, with one exception: a page that the GUIDE's rule or the operator says is not to be copied (a passport copy inside a file) stays `unreadable`, its text one bracketed line saying what it shows and why it was not copied (`[A passport page of a director: not copied, by the GUIDE's rule on identity documents.]`), and the copy is `partial`, which is true.

`N` counts pages from 1, as a PDF viewer does, and is the number to cite, also where the page itself prints another number (`iv`, `A-3`). What a form's fields hold is listed under `Form fields:` in the page's text, as far as the PDF gives it as text, except a field the PDF marks hidden, which is left out; a page with a form field is always in `look_at`, because some choices show only on the page. So is a page with a mark or note added to it (a pen cross, a highlight), because a drawn mark is not in the text, and a page the PDF stores rotated, whose text comes without its layout, so that a table on it can read out of order. `look_at` is a hint, not a complete list: a page not on it can still show something its text lacks, such as a mark drawn into the page itself. A line of the document's own text that looks like a marker is stored with a backslash in front (`\[p.3]`): it is text, not a page break. The copy's `text_status` follows from its pages: `partial` when at least one page is unreadable, otherwise `scan` when at least one page was read from an image, otherwise `text-layer`.

With `look_at`, `pdf_to_text` returns `why`: for each reason that applies, the pages it applies to, in this order, a page under every reason it has. What you do with each:

1. `not read yet: read it from the image`: the page is `unreadable`, whatever made it so; any text it kept is incomplete. Read the whole page from its image and write it, state `scan`; it stays `unreadable` only where you cannot read the image or the page is not to be copied (`[p.N | unreadable]` above).
2. `an image is drawn over part of the text: go by the image`: a tenth to under half of its glyphs lie under an image drawn after them (a signature or a stamp over a typed block, a pasted picture over words), so the text can hold words the page does not show. Compare the two; where they differ, write the page as the image shows it.
3. `the text reads oddly`: the text has almost no spaces for its length, or many characters that stand for an unknown glyph. It is kept as it is; where it is not usable, write the page from the image.
4. `an image over part of the page may hold words the text lacks`: images cover more than a tenth of the page. Where one holds words or a table, write the whole page out.
5. `form fields: a choice may show only on the page`: see which box is ticked or which option shown; write the page out where the page shows a choice the text lacks.
6. `a mark or note was added to the page`: a pen mark, a highlight or a note is not in the text; write the page out where it carries words or a choice. The image shows a note as its icon, not always its words: where you cannot read them, the `Reading:` line says the page carries a note that was not read.
7. `stored rotated: a table may read out of order`: write the page out where a table on it reads out of order.
8. `the PDF library could not read it cleanly`: compare text and image; write the page out where they differ.
9. `text is used as a stencil: check which words show`: some words cut the shape for what is painted next (a heading filled with a picture) and may or may not be painted themselves, so the text can hold words the page does not show, or the same words twice. Compare the two; where they differ, write the page as the image shows it.

`small_images` lists the pages, not on `look_at`, that carry an image over a tenth of the page or less: a logo, a signature, a stamp, a pasted clipping. The converter does not tell these apart. Look at enough of those pages to know what the small images are: a letterhead that runs through the document needs one look; a signature, a stamp or a clipping needs its page looked at, and a clipping with words makes the page one to write out. Both lists are hints: content drawn into a page as lines is on neither.

## Indexes

A section's `INDEX.md` is a view of its cards: there to route a reader to the right card, and rebuilt from the cards whenever the two differ. Its first line is a title, `# {folder name}`, with the section's name in the owner's language after a `·` where the GUIDE gives one. Then the line `Generated from _records/ · as of YYYY-MM-DD · N records · baseline v1`: the day the index was last rebuilt from its cards, at tidy-up, and the number of rows it then had. Then the table, opened by exactly this header row:

`| ID | Date | Title | Type | Status | Parties | File |`

A long section may put a `## {year}` heading above a table per year, each with the same header row. Every row comes from `index_row`, never from hand, so a row always says what its card says: the title with `title_en` in brackets, the parties joined by `; `, the original's file name, and for a `missing` record `missing: ` and where the original is. A see-also entry is a plain line outside the table that starts `→ {id}`, for a record whose home is another section.

A filing costs one edit: the new row goes directly after the table's last row (`edit_text_file` with `old_text` that row and `new_text` that row, a line break and the new row; in a table with no rows yet, do the same with the separator line under the header, `|---|---|…|`, and where the file has a table per year, so that this line occurs more than once, with the year's heading, the header row and the separator line together; a new year's heading and table go after the file's last row in the same way). It touches nothing else. Where the index as you read it already has this card's row, word for word as `index_row` gives it (a rebuild can add it first), add none; a row with the same id that is not this card's is a collision: add yours and report it. One exception: a document that completes a `missing` card adds no row, because that card's new row takes the place of its `missing` row. Tidy-up puts the rows in date order, oldest first, and brings the generated line up to date, so between tidy-ups N may be lower than the number of rows.

An index holds at most 150 rows (see-also lines included) and 20,000 bytes. Drive returns a text file in parts of about 23 KB and gives no etag for a file read in parts, so below this size every index is read whole, with the etag a safe edit needs. A section always has one `_records/` and one `INDEX.md`. When its index reaches either limit, the section itself is split into two sections, for example by period: the two keep the section's number with a letter (`50a-Contracts-until-2019` and `50b-Contracts-from-2020`) or take the next free numbers. That changes the archive's layout, so the keeper proposes it to the operator like any change to the GUIDE, and then carries it out as one batch: the documents of the new section move to it with their cards and text copies, the paths in those cards are updated, both indexes are rebuilt with `index_row`, and the GUIDE and the root `INDEX.md` list the new section.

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

Write in this order: the original (moved into its section and locked), the text copy, the card, the index row, the log line. Each step leaves something a later look can see, so an interrupted filing shows how far it got: an original of this archive ("Layout") in a section without a card is unfinished, and the card, which is the record, is only written once what it points to exists. Change an existing file only with the `etag` from the read your change was based on. If Drive refuses the etag as stale, someone else wrote in between: read again and re-apply your change where it is not already there; never force it. Before you create a file, search for its name, so that a retry cannot leave two.

You may move or rename files, correct a card and bin an exact duplicate without asking. Give each affected card a History line and the archive one log line with the id, files, old and new paths where changed, and why. Use `move`, `rename`, `edit` or `trash`. A correction in one write needs no plan. Take a listed duplicate off the card with its History line before binning it. Recovery is by Drive's bin and the log alone.

**A change in several writes.** Before the first write, plan on the card with a History line starting its text with `under way:`. Name each file by present path and Drive id and give its new path or “to the bin”. Change files, card, rows, notes and see-also lines in order. Then write the log line, checking for it first on a retry. Last on the card write `done:` in History. Each `under way:` needs its own later `done:` of the same verb. For removal close before binning the card and taking out its row. Finish an open change before anything else changes the card. Check each id's name, place, lock and bin state with `get_file_metadata` and recorded hashes with `get_file_checksums`. Do only outstanding writes. If a state is unknown, leave the change open and tell the operator. If it fits neither the old state nor the plan, change nothing and ask. See `corrections` for the steps.

`_archive/log/YYYY-MM.md` has one line per event in the archive (a filing, a move, a GUIDE change, a tidy-up, a migration): `- 2026-12-14T10:40 | specialist:law | file | th-91be07 | filed from _inbox to 50-Contracts` (when, who as the agent's role, verb, id or `—`, what; a line taken over from a legacy log may carry a date alone). Start a new part (`2026-12-2.md`) before a part passes 16 KB, for the same reason as the index limit: the log is then always read whole and appended to with its etag. A batch of edits writes its log lines in groups that each fit what is left of the part, and a new part starts between two groups, never inside one; a part still never passes 16 KB. A log line lost to a race can be rebuilt from the cards' histories; the History on each card is the authority.

## Notes

`00-Notes/` holds what agents write from the records: key facts, obligations, a timeline. A note's header gives `kind`, `as_of`, `status` (`current` or `superseded`), `sources` (ids), `author` and `review_by`, and every factual sentence ends with a citation, `(th-91be07 p.4 clause 4)`. Keep one note per fact that can change. A note is a view: the records it cites are the authority. A memo received from outside is a record with a card; a memo an agent writes is a note.

## Tidy-up

The keeper's upkeep, kept to facts that can be looked up. List, then finish or report each:

- open changes (`check` every card), finished first as in `corrections`; a change that cannot be finished yet is reported, and its record's index row is left as it stands until it is;
- unfinished filings: an original in a section with no card that belongs to this archive ("Layout"): its id in its name, or, in a `frozen/` folder, a text copy of this archive that names it;
- orphans: a card or text copy whose original is not there (search for the id in file names before you call it lost), and what belongs to another archive: a `GUIDE.md` under the root that declares a baseline, other than the root's own, or a record with another prefix, each reported and left where it is;
- two records with one id, or two cards with the same original `sha256`; join records only after checking the originals on Drive (`corrections`);
- old signed copies, proposed together after reading the signature images, and cards still on `review`, each with a proposed term, asked about once in the report;
- originals that are not locked, and anything left in `_inbox/`;
- cards or indexes on which `check` reports a problem, and a legacy dump still named `.text.md` (an entry with role `text` and `text_status` "none"): rename it `{base}.dump.md` (where a file of that name is already there, with the next free number, as `corrections` does on a collision), a `rename` as in `corrections`;
- indexes: rows that differ from `index_row` of their card, rows out of date order, and a generated line that is out of date. Rebuild an index from its cards: read it and keep its `etag` before you list its `_records/`. A record row that repeats another record row word for word, in the index as you read it, counts once. Each card you find gives its row, as `index_row` gives it, in place of the row the index had for it; the row of a record with an unfinished change stays as it stands (above). A rebuild takes nothing else out. Where the index has more rows for an id than you found cards with it, look for the missing card by name, in this archive. For a card found in another section with no unfinished change, make sure that section's index has its row before taking it out of this one. Where the look finds none, the rows over stay as they stand and are reported: Drive's search leaves files out, so a card not found is not a record removed, and such a row goes only on the operator's word. Where you cannot tell which of an id's rows was a found card's, keep them all. One `edit_text_file` call with that `etag` replaces everything from the generated line to the last row; where it is refused as stale, start again from the reading.

When the operator asks for it, also download each original and compare its hash with the card. Matters of judgement (a stale note, two documents that seem to contradict each other) are reported, not rewritten. One `lint` line in the log says what was found.

## What `check` reports

`check` looks at mechanical facts only and never changes anything. **A card**, given with its file name: the encoding and line ends; the header parses, every value is double-quoted, every non-empty list is in block style, no key is written twice and no YAML anchor or alias is used; the fields marked "yes" are present, with `title_en` unless the language is `en` or `unknown`, a `role` and a `path` that ends in the file's name on every entry in `files`, and `text_status` on a `text` entry; every field of the table has its shape, which is one value, or a list of values for `parties`, `replaces`, `replaced_by` and `related`; `type`, `status`, `access`, `role` and `text_status` hold vocabulary values; the id is well formed, and `date`, `status_as_of` and `filed` are real dates; a `missing` card has `files: []` and any other card exactly one complete `original` entry, with `format`, `bytes` and full `sha256` also required on every `partly-signed` entry; the `## Summary` and `## History` headings are there; the file name is `{date}_{slug}_{id}.md` and agrees with the header's id and date. Three findings on a card are warnings, not problems: `change_unfinished` for each verb with an open plan, a retention class outside the baseline, and a size above 4,096 bytes, measured without the `## History` section, since the target is about how much a reader must take in and History is never traded against content. **A section `INDEX.md`**, given without a file name or with the name `INDEX.md`: the title line, the generated line, the header row with its separator line directly under it and the rows directly under that with no line between them, every row ending with `|` and holding seven cells, no id twice, and the two limits; an N that differs from the number of rows is a warning, since tidy-up refreshes it. Three more warnings are about lines Markdown shows otherwise than they are read: a table line with a tab or four or more spaces before it (`indented_line`: Markdown shows it as code), a separator line directly under another (`repeated_separator`: it shows as a row of dashes), and a line under the table that holds at least six `|` and does not start with one (`row_without_pipe`: a row pasted without its opening pipe, which is not read as a record). Every other line outside the table (a see-also line, a note, a heading) is accepted without comment. The root `INDEX.md` is a map, and `check` does not fit it. Whether a title, date, type or summary is right is yours to judge.
