# Defining a new archive

An archive is defined with the operator before anything is filed into it. The definition is two files, the archive's `GUIDE.md` (its rules, for agents) and its `README.md` (the page people start from). Nothing goes into a new archive until the operator has approved both. The reason is that the choices made here (what belongs, which sections, who keeps it) are the ones that are expensive to change once hundreds of documents follow them.

Draft from what you find, and ask only what you cannot find. The operator should get one message with a finished proposal and the few questions that are really open, not a questionnaire.

## Look first

- The documents themselves: the folder the operator points at, what waits in an `_inbox/`, what they sent. What kinds are there, in which languages, for which person or company, over which years?
- The names of existing folders as hints to the owner's vocabulary. The papers decide what sections to propose.
- What the operator has already said about the archive, here or earlier.
- Which agents are installed now, and which of them can write to Drive: the keeper is one of those.
- Where in Drive the archive would sit, and who can already open that place (Drive `get_folder_tree`, `search_files`, `get_file_permissions`).

## What to settle

1. **Scope.** Which documents belong and which do not, and where the ones that do not belong go. One archive per owner: a company and a person get one each.
2. **Name, owner and id prefix.** The archive's name is the first line of its GUIDE, and once the archive is registered it never changes. Before you propose a name, search Drive for a GUIDE that already bears it (Drive `search_files`, `title contains 'GUIDE'`): an archive can exist that the register does not list. A search can miss a file, so the proposal also asks the operator whether another archive already goes by that name; a clash is settled with the operator first. The prefix starts every record id (`th-91be07`): a lowercase letter, then up to seven lowercase letters or digits. Two or three letters taken from the owner's name are enough. It never changes afterwards. The archives one operator has take different prefixes, so that their ids are told apart at a glance; a prefix still does not prove which archive a card is in.
3. **Sections**, from the papers themselves, in the owner's vocabulary. Numbered folders (`10-Corporate`), about ten at the root, at most three levels deep, year folders for the originals where a section is yearly (`30-Tax/2025/`), and `90-Matters` for deals, disputes and projects that start and end. Two starting points, to cut to what the documents show:
   - a company: `10-Corporate`, `20-Annual-accounts`, `30-Tax`, `40-Banking-finance`, `50-Contracts`, `60-Participations`, `70-Advice-correspondence`, `80-Insurance`, `90-Matters`;
   - a person: `10-Identity-civil`, `20-Estate`, `30-Property-mortgage`, `40-Banking-investments`, `50-Insurance-pensions`, `60-Tax`, `70-Work-income`, `80-Contracts-subscriptions`, `90-Matters`.
4. **Local rules.** Extra card fields a section needs (a contract's `notice_period`), kinds of document the baseline's `type` list does not name, and local retention. A local kind is not a new `type` value: the list is closed and `check` refuses any other value, so such a document is filed as `other` with a `type_note` saying what it is, and the GUIDE lists the notes in use. Retention may only be longer than the baseline's, never shorter. Give each local rule its reason, so a later reader can tell whether it still applies. The template carries a default rule for restricted records (which personal details make a record `restricted`): ask whether it fits this archive as it stands, or should be wider or narrower.
5. **The keeper.** The one agent that files, edits and tidies this archive, chosen from the agents installed now. It must be able to write to Drive. Every other agent reads. The register's list of agents helps, but it is not the list of agents installed. On a platform that keeps a register of archives (Casa), the register records the keeper and the GUIDE's keeper line is `Keeper: in the register of archives`. Elsewhere the GUIDE names the keeper by the name it goes by and its role, as `Keeper: Sam (specialist:law)`: the role decides who the keeper is, the name is for people.
6. **The place.** The archive's root folder in Drive, and who else may read it. It is not inside another archive's folder and holds none: the folders of two archives stay apart. Sharing is the operator's to approve; you do not widen it on your own.
7. **The inbox.** Whether the keeper looks in `_inbox/` on a schedule (and how often), or only when the operator asks. If the keeper cannot schedule its own work, say so: then the sweep happens when the operator asks, or an agent that can schedule sets a reminder.
8. **For the README.** Where the paper originals are, whom to contact, and where passwords are kept (the README says where; it never holds one).

## Propose, then build

Fill in `guide-template` and `readme-template` and send both to the operator in one message, with what you assumed and what you could not find. A part only the operator can fill stays "to be filled by the operator". For example:

> Here is the archive I propose for Test Holding B.V.; the GUIDE and README are below. I took the sections from the papers I read and left out insurance, because there are no such documents. Two things I could not find: should board minutes get their own section or sit in 10-Corporate? And should I look in `_inbox/` every Monday, or only when you ask?

When the operator has approved, build the empty archive with Drive `create_file` (a folder is `contentMimeType` "application/vnd.google-apps.folder"; a text file (the baseline copy excepted, below) is `textContent` with `contentMimeType` "text/markdown"):

- the root folder, with `README.md`, `GUIDE.md` and the root `INDEX.md` (the map of sections);
- `_inbox/` and `00-Notes/`;
- each section folder, with `_records/` and an `INDEX.md` that has its title, the `Generated from` line with `0 records`, the header row, and under it the separator line `|---|---|---|---|---|---|---|`, which the first filing needs to find (`baseline-v1` shows the form; run `check` on it). A yearly section gets exactly the same, once: its one `_records/` and one `INDEX.md` serve all its years, and its year folders hold originals and each record's other PDFs and are made when a year's first document is filed;
- `_archive/` with `baseline-v1.md`: never type it. `read_reference` with `name` "baseline-v1" and `as_file` true gives a `handoff_path` and a `sha256`; Drive `create_file` with that `handoff_path`, `title` "baseline-v1.md", `parentId` the `_archive/` folder and `contentMimeType` "text/markdown" stores the plugin's file as it is, and its result's `sha256` must equal the plugin's. If the tool refuses or the hashes differ, the archive is not ready: do not register it, and tell the operator what is built and what is still owed. In `_archive/` also make `log/` with the month's first line (`guide`, "archive defined, approved by the operator").

A build that was cut short, or a `create_file` that answered "Not confirmed:", is taken up from what is already there: look before you create a folder or a file, and make none twice. In a build you began in this session, make `_archive/` and its `baseline-v1.md` as above. In a build taken up again, look twice for each (the parent folder's listing, and Drive `search_files` by the name in it). A `baseline-v1.md` you find is checked by its hash (Drive `get_file_checksums`, or the `sha256` Drive `download_file` returns); where it differs from the plugin's (an earlier plugin typed it), replace its content with Drive `upload_file_revision` (the file's id, the `etag` `download_file` gave, the plugin's `handoff_path`) and check again. If you find no `_archive/`, or no `baseline-v1.md` in it, tell the operator and make it on the operator's word: a look that finds nothing does not prove there is none.

On a platform that keeps a register of archives, register it last: `archives` with your role gives the register's state, then `register_archive` with the GUIDE's name and prefix, `storage` "drive", the root folder's id, its place, what it holds, and the keeper the operator approved (reference `register`). Then tell the operator, briefly, that the archive is ready and how to add a document.

## Afterwards

The GUIDE changes only by proposal to the operator: a new section, a new local rule, a new keeper. A section whose index is full is split into two sections in the same way; `baseline-v1` ("Indexes") says what the keeper then moves and rebuilds. Each change is one `guide` line in the log. When the operator names a new keeper on a platform that keeps a register of archives, the keeper is changed with `change_keeper` (reference `register`) and the GUIDE's keeper line is left as it is. Elsewhere the keeper line in the GUIDE changes and nothing else in the archive does; when the keeper only goes by a new name, the line's name changes and its role stays.
