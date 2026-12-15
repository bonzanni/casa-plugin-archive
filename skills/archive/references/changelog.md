# Baseline versions

The baseline is the set of rules an archive follows. It has its own whole-number version, separate from this plugin's version: a plugin release can improve wording without changing the baseline. An archive says which version it follows on line 3 of its `GUIDE.md` (`Follows baseline: casa-archive v1`). This plugin carries the full rules of every version listed here, so you can read and keep an older archive by its own rules.

## Versions

- v1 — 2026-12-15 — first version. Rules: reference `baseline-v1`.

## Upgrading an archive

There is nothing to upgrade to yet. When a later version exists, its entry above will list what changed and what a keeper does to an archive to follow it. The way of working is fixed now:

1. Only the archive's keeper upgrades it, and never silently. Propose the upgrade to the operator as one batch: what changes, in how many files, and what stays as it is.
2. After the operator agrees, apply the changes. Originals are not touched: an upgrade changes cards, indexes and the GUIDE, never a document.
3. Change line 3 of the GUIDE last, so that the archive declares the new version only once it follows it. Add the new baseline's text to `_archive/` beside the old one.
4. Write one `migrate` line in the month's log.

Until then an agent that knows a newer version than the GUIDE declares reads and writes by the older rules, and an agent that knows only an older version reads and does not write.
