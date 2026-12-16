# Converting a legacy archive

A legacy archive is a folder of documents that follows no baseline: its GUIDE declares none, or it has no GUIDE. Converting it means building a v1 archive from it, in a new place. The legacy folder stays exactly as it is, because its files are originals and the first floor covers them; what becomes of it afterwards is the operator's decision.

Define the new archive first (`define-archive`): the legacy folder's own names and notes are the best source for the sections, and the operator approves the GUIDE and README before you convert anything. Then convert, by the rules below. They exist because a legacy archive is organised by file, and v1 by document.

## The rules

1. **One card per logical document, not per file.** Where two files are the same document in two formats (a Word file and the PDF made from it), they share one card: the PDF is the `original`, the Word file the `source`. Decide from the content and from any log the archive kept. A shared file name is a hint, not proof. Ask the operator where you cannot tell.
2. **A legacy text copy belongs to the file it was made from**, as its own header or the archive's log says, never by file name alone. Leave a copy whose source is unclear unassigned, and list it for review.
3. **Reuse legacy text only for a page the PDF gives no text of its own.** Run `pdf_to_text` on the original and go by each page's state, which `page_image` shows as the page's marker line. `look_at` alone does not tell you: it also lists pages that have their text, such as a page with a sizeable image or a form. A page marked `[p.N]` keeps the PDF's own text, and the legacy copy is not used for it. For a page marked `unreadable`, write the legacy copy's text for that page with `set_page_text` and state `scan`: text for a page without a text layer came from reading its image (OCR), whoever did it. For a page marked `scan`, compare the scanner's text and the legacy copy's with the image and keep the better reading: you judge. A page the legacy copy left empty is read from its image, like any scanned page. A legacy copy that was shortened, summarised or redacted does not cover the page: take the text from the original.
4. **A text dump of a Word file or spreadsheet is kept only where that file is the record's original.** It is not a text copy in the baseline's sense: it has no page marks, so nothing in it can be cited by page. Keep it as it is in `_records/`, under the original's base name with `.text.md` after it (the name a text copy would have), so that a search finds the document's words. List it in the card with role `text` and `text_status` "none" (the original's own entry carries "none" as well), and say in the `Reading:` line that the text is a legacy dump without page marks. Where the dumped file is the `source` of a PDF (rule 1), leave the dump out and list it in your report: the PDF's page-marked text copy already has that name, and is the record's text.
5. **Notes become notes.** A legacy README or notes file that explains a group of documents becomes a page in `00-Notes/`. Keep whatever numbers or codes it uses for things, so that older references to them still lead somewhere.
6. **A legacy log becomes history.** Each of its rows about a document becomes an early History line on that document's card, with its own date, and the rows together open the first monthly log. Then add one `migrate` line per card for the conversion itself.
7. **Superseded originals get cards too**, with `status: "superseded"` and `replaced_by` naming the record that replaced them. An archive that only shows current documents hides how things came to be.
8. **Working material stays out.** Drafts of figures, scratch files and inputs for work in progress are not documents of record. Say what you left out and why.

Everything else is ordinary filing: the id comes from the original's hash, `filed` is the day of the conversion, names follow the baseline, and every card and index passes `check`. Where the legacy archive sorts a section by year, the new section may keep year folders, and those year folders hold originals only: its cards, text copies and rows go in the section's one `_records/` and one `INDEX.md`. A legacy section with more documents than one index holds (`baseline-v1`, "Indexes": 150 rows or 20,000 bytes, and the bytes usually run out first, from about 110 rows) is split into two sections when the new archive is defined.

## An example

A legacy folder `contracts/` holds `spa-target.docx`, `spa-target.pdf`, `text/spa-target.txt` (its first line says "from spa-target.pdf, 12 pages"), `cap-table-2026.xlsx`, `text/cap-table-2026.txt`, `old/articles-2019.pdf` and `articles-2024.pdf`, and a `LOG.md` with one row per file added.

- `spa-target.pdf` and `spa-target.docx` are one document: one card, `th-91be07`, with the PDF as `original` and the Word file as `source`. The text file names the PDF as its source, so its pages are reused for that record's text copy on the pages where `pdf_to_text` found no text.
- `cap-table-2026.xlsx` has no PDF, so the spreadsheet is its record's `original`, and its dump `text/cap-table-2026.txt` is kept as that record's `.text.md`, with `text_status` "none" on both entries. A dump of `spa-target.docx` would be left out: that record's text is the PDF's text copy.
- `old/articles-2019.pdf` gets its own card with `status: "superseded"` and `replaced_by` the id of the 2024 articles; the 2024 card lists it under `replaces`.
- The `LOG.md` row "2026-07-02 added spa-target.pdf" becomes the first History line of `th-91be07`: `- 2026-07-02 | legacy log | file | added spa-target.pdf`. The line after it is the conversion's: `- 2026-12-15 | keeper | migrate | converted from contracts/`.

## Review

Convert into a place the operator can look at before it becomes the archive. Report in one message: how many documents became how many records, what you left out (working material, and dumps of `source` files), what is unassigned, and where you were unsure (the same doubts are in the cards' `Reading:` lines). The operator reviews the result and decides what happens to the legacy folder. You do not change or delete it.
