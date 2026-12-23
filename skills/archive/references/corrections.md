# Corrections and signed copies

You may move a record, rename files, put a card right and bin an exact duplicate without asking. When the operator tells you to make a change, make it and report it in one line: what follows from it (a GUIDE line that no longer fits, a term to settle) is a note in that line or a proposal, not a question back. A part in curly brackets stands for a value. Use the searches in `baseline-v1`, always within this archive, with every page of results. For a hash use Drive `get_file_checksums` or, where it is unavailable, `download_file`. Before the first change, check `_archive/baseline-v1.md` line 2 as the skill says: for an earlier text, follow `changelog` before you change anything.

## A change in several writes

1. Before you change anything else, append one History line to the card. Use `move`, `rename`, `edit` or `trash`. Start its text with `under way:`. Say why. Give each file's present path and Drive file id, then its new path or "to the bin". Include the card and name any file to be made.
2. Change the files, then the card, then the rows, notes and see-also lines that point at what changed. A removal has its own order below.
3. Write one log line with the record id, the files, old and new paths where they changed, and why. On a retry look for that line before appending it. Last on the card, append a History line of the same verb starting `done:`. Never close a change with work outstanding.

**To finish a change**, at filing as at tidy-up, follow the open plan before changing that card in any other way. For each Drive id use `get_file_metadata` to check the name, place, lock and whether the file is in the bin. Check each recorded hash too. If you cannot establish a file's state, keep the line open and tell the operator which file. If anything fits neither the old state nor the plan, change nothing and ask. Otherwise do just the writes still needed, through the log and `done:`. A name alone never proves which file you have.

**The card in one edit.** For the changes below, prepare the whole card with its History intact. Run `check` with its intended name. The open change warns until you finish it. Use one Drive `edit_text_file` with the card's `etag`, the whole stored card as `old_text` and the whole new card as `new_text`. If refused, read again and redo the edit from that reading. Give every other card you correct its own History line too.

**One write.** Fixing a card or binning an unlisted exact duplicate in `_inbox/` needs no plan. Write one History line where a card is involved and one log line with the same details as above. Verify the bytes against the file staying here. If the record lists both copies, remove the duplicate's entry and add its History line in one edit first. Only then bin that copy with `trash_file`. A stop between the two leaves an unlisted spare. Recovery is by the log and Drive's bin. Make no trash folder or extra copy.

## Moving a record

For a paper in purchases that belongs in identity, plan a `move` of every listed file and the card. Keep the record id. Use `update_file` with `parentId` for each. The locked original can move as it is. Put it and the record's other PDFs in identity's year folder where it has one. The card, text copies and a kept dump go in identity's `_records/`. Leave each text header's `source` as filed.

In one edit bring the card's paths, type and access into line with identity's rules, including the reason where restricted. Add the new `index_row` to identity's `INDEX.md` before removing the old row. Correct notes and see-also lines. Then the `move` log line and `done:`.

## Taking a record out

"Take th-91be07 out, it's not mine" is enough. Ask nothing more.

1. Read this archive's card. Only its `files` and the card itself go. Find their Drive ids. The search `title contains 'th-91be07' and '{root id}' in ancestors` gives candidates and can miss files. Exclude longer ids such as `th-91be07a`. Report unlisted files with this exact id and leave them alone. Never touch a sister archive's record.
2. Write the `trash` plan with the operator's words and date. If a listed file cannot be found, name it in the open plan and the reply. Stop until you can complete the plan with its id.
3. Use `trash_file` on text copies and other files first, the original last. Only `get_file_metadata` showing a planned id in the bin establishes that it already went. Never bin the card while any listed file might remain.
4. Fix see-also lines and notes citing the id. Drop the sentence or say when the record was taken out.
5. Log `trash` once with the id, title and every path. Write `done:` on the card **before** binning it.
6. Bin the card, then remove its row from `INDEX.md`.
7. Tell the operator in one line what went and that it stays in Drive's bin for 30 days.

An open removal needs no new instruction. After `done:`, never repeat it. A card left without its original could also be half restored. Report the orphan and let the operator decide. Never bin it on your own. Tidy-up keeps and reports a row whose card it cannot find (`baseline-v1`, "Tidy-up"), reports a restored record and makes its row again.

## Joining two records

1. Verify both originals' bytes on Drive with `get_file_checksums`. Card hashes alone are not proof. Keep the record filed first, since others may cite it.
2. Keep every other file of the spare unless the kept record has the same bytes. This includes sources, translations, stages and attachments. Use the kept base and the usual suffix, adding the next free number on a collision. A stage takes the next unused stage number. Its text follows it. A legacy dump joins unchanged with its `text_status` "none". Only page-marked copies get the header and page work below.
3. Plan one change on the kept card first (`edit`, "joining {spare id}"). Name both records and every spare file by Drive id. Keep the spare card's links in this plan for step 7. Give each its destination or mark it for the bin, including the spare card itself. Then on the spare write `trash`, "under way: joining {kept id}, the plan is on its card". Resume from that plan whichever line you find. Never run a separate removal on the spare.
4. Move and rename unique files with `update_file`. Unlock a locked file before renaming and lock it again. For each moved page-marked copy use `download_file`, then `set_page_text` with the kept `record_id` and new `source_path`, then `upload_file_revision` with its id and etag. On a retry a header already bearing the kept id shows that revision was made. Before discarding the spare original's page-marked copy, compare it page by page with the kept one. For each difference read the page image and correct the kept copy where needed. Keep the `Reading:` note. For every revised copy, moved or corrected, use the last `set_page_text` result for `text_status`. Refresh any recorded `sha256` and `bytes` from `download_file` on the new revision or remove those fields.
5. In one edit add the joined entries to the kept card, each PDF with hash, format and bytes. Carry over everything it lacks from the spare, including Summary notes and links.
6. Bin only what the plan marked, including the spare original and its duplicate text, then the spare card last. The spare's old list still names joined files. They stay.
7. Redirect citations to the kept id in notes, see-also lines and other cards' `replaces`, `replaced_by`, `related` and `part_of`. Look for the spare id in those fields of every card in this archive: joining runs at tidy-up, which reads them all (found both ways `changelog` gives: the `_records/` listings and the indexes). Links are not always written on both cards, and a `fullText` search can leave a card out, so neither the spare card's own links nor a search is enough alone. Give each changed card a History line. Remove the spare row. Write one `edit` log line and `done:` on the kept card.

## A fuller signed copy

Before the first swap the keeper and every reader must run plugin 0.3.0 or later. An older reader could take the arriving file for the outgoing one before the card changes.

With no match on the hash, compare parties, terms and signature pages of both copies with `page_image` before giving out a new id. A changed agreement gets a new record and `replaces`, and so does the signed version of a held `draft`. Ask if unclear. For the same agreement, swap only if every signature on the original is present and there are more. A different scan with the same signatures is neither a swap nor a stage. Ask in the same reply and usually propose leaving it out. If a new arrival has only a subset of the original's signatures, ask too.

1. Confirm with `archives` that you are still the keeper. Take the fuller copy into `_inbox/` as at filing. Read it. Use the last signature's date with the existing slug and id for the final `{base}`.
2. Plan an `edit`. Include the inbox file's id and hash, the outgoing original's next unused stage name and its text, and every new name if the date changed.
3. Unlock the original (`update_file`, `readOnly` false), rename it to its stage name and lock it again. Rename its text to match. Keep earlier numbers. If the date changed, give every other listed file the new base too and move the PDFs to the right year as for a corrected date. Unlock and relock each locked file you rename. Leave the bytes alone.
4. Use `update_file` to move the arriving copy to the section or new year folder as `{base}.pdf`. Lock it with a second `update_file` as at filing.
5. Make its text with `set_page_text` using the record id and new path. Search for `{base}.text.md` first, then `create_file` in `_records/` if absent.
6. Read the signature images again. In one card edit keep the id and every earlier file with its new path. Give the outgoing PDF role `partly-signed` with its hash, format and bytes. Keep its text. List the arriving PDF as the only `original`, with its text. Update signatures, status (usually `final`), `status_as_of`, date, Summary and `Reading:`. Rename the card with `update_file` if the date changed.
7. Replace the row with `index_row`, moving it to the new year's table where needed. Fix references and re-read the card against the images. Then log `edit`, write `done:` and tell the operator briefly.

If work stops after upload but before step 2, the copy is an ordinary inbox item. Look up its hash, recognise it again and resume at step 2. After the plan, finish as above, checking every write by id and reading the images again before writing the card.

## Another stage

An incomplete set with a signature the original lacks (B alone where A alone signed the original) joins as a stage. Take it in and plan an `edit` as above, naming its id, hash and next unused number. Keep the original, date, status and base. Move it beside the original and lock it. Make its matching text in `_records/` as in step 5, using the stage name from `baseline-v1`. Add only those two entries in one edit. Use `partly-signed` with hash, format and bytes for the PDF. The row stays. Log and write `done:`.

## Old signed copies

At tidy-up find `.signed-copy` and `_signed-copy` files and entries with role `signed-copy`. Read the signature images. Propose the changes together in one batch. Name ambiguous cases and leave them alone.

After agreement, swap each fuller copy from step 2 on the existing files. At step 4 unlock, rename and move it, then lock it again. Once the old text has moved aside, rename the signed copy's own text to `{base}.text.md` if its `source_sha256` matches the signed PDF. Otherwise do step 5. Update existing entries in place. Keep the bytes unchanged.

Compare an old signed copy's signatures with the original's as for a new arrival. One with the same signatures (another scan of the original) stays as it is: name it in the batch as a doubt, with a proposal. For an old signed copy whose incomplete set has a signature the original lacks, plan an `edit` instead. Unlock it, rename to the next unused stage name and lock again. Rename its matching text too. Change its entries in place to the new paths and PDF role `partly-signed` with hash, format and bytes. Log and write `done:`.
