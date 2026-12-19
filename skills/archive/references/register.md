# The register of archives

On Casa this plugin keeps a register of archives: which archives exist, where each is, what each holds, and which agent keeps it. Every agent that has the plugin reads the same register. Four tools serve it: `archives` reads it and writes nothing; `register_archive` adds an archive or updates one; `set_access` records which archives an agent uses; `change_keeper` hands archives to another keeper, and only after the operator approves it on a card. A platform that gives the plugin no data folder keeps no register, and every one of these tools says so; another platform that gives one keeps a register in the same way, without the approval card (see the end of this file).

## Who keeps an archive

On Casa the register is the only record of who keeps an archive. You file only when `archives`, called just before that filing, names your role as the keeper (the skill says this rule in full). What you find, and what you do:

| `archives` says | The agent |
|---|---|
| the archive is registered and you are its keeper | files |
| the archive is registered and another agent is its keeper | reads; hands papers to that keeper |
| the register answers, and the archive is not listed (also: the register is empty) | reads; files nothing; tells the operator (through the agent it works for, if it works for one). The operator says who keeps it, and it is registered. A keeper named in the archive's GUIDE is offered to the operator as the proposal and is not acted on |
| the register cannot be read | reads by the GUIDEs; files nothing; registers nothing; tells the operator; tries again later |
| a registered archive whose GUIDE or README still names an agent (an archive from before the register) | the register is right and the old line means nothing. Its keeper proposes to the operator to replace the line, as every change to a GUIDE is proposed, and replaces it once the operator agrees, with a `guide` line in the log |

A registered archive's GUIDE says `Keeper: in the register of archives`, and its README names no keeper, so there is no second record that could differ from the register.

## What an entry says

`archives` gives the register's state, every archive and every agent, and what to do next where that applies.

- An archive: its `name` (the first line of its GUIDE), `storage` (`drive`), `root_id` (the folder's id in Drive, which survives a move or a rename), `place` (where the folder is), `prefix` (the start of every record id), `holds` (what it holds), its keeper by name and role, and `status` (`active` or `retired`). For you it adds one word: `keeper`, `reader` or `not yours`.
- An agent: its role, its name, its archives (the word `all` or a list of names), and `set`, the day the operator's answer about its archives was recorded. An agent without `set` was entered only because it was made a keeper, and still owes the operator's answer.
- Kept in the register's file for people, and not returned by `archives`: the day each archive was added, the day its keeper took it on, and the newest 50 changes.
- The state: one word, such as `k3f9-7-3`. Every write names the state you last saw, as text, and is refused when what it depends on has changed since. `register_archive` and `change_keeper` look at the first two parts (the list of archives); `set_access` looks at all three, so a change of access by another agent refuses it too. A write's answer gives the state for your next `register_archive` or `change_keeper`; before a `set_access` that follows one of those, call `archives` again.

While there is no register yet, `archives` gives the state `0`. A write on `0` starts the register, adds nothing, and says so: call again with the state it gives. If you expected archives in it, the register was lost (below).

## The two questions

An agent that is not in the register, while it lists archives, asks the operator two questions: whether it gets all archives or only some, and whether it is to keep any of them. `archives` tells you when you owe them. Record the answer with `set_access`: `give` is `["all"]` or a list of names, `take` a list of names to take away, and neither of the two records that the operator answered without changing your list. Taking one name from `all` leaves every other registered archive by name, retired ones included. A keeper's own archives cannot be taken from it.

In a chat with the operator you ask there. Working for another agent, you put the two questions in what you hand back, for that agent to pass on. Until the operator has answered you may read any registered archive to do what you were asked, and you file nothing. Nothing records that you asked: you ask again when you next start, until the answer is in the register. If you were made a keeper before you were ever asked, you file in what you keep and, where there are archives you do not keep, still ask whether you get all of those or only some.

Asked about an archive that is not among yours, say so, name its keeper, and ask the operator whether to add it. Nothing stops you from using it: this is a rule you follow, not a lock.

## Registering an archive

Told about an archive ("you have an archive at …, you are its keeper"), read its GUIDE, then call `register_archive` with the keeper the operator named. If the operator named none, ask, and propose the agent its GUIDE names, if any: a name in a GUIDE is a proposal, never what you record unasked. An archive that already has a recorded keeper gets another one only with `change_keeper`, also when the operator says it as "you are its keeper". A new archive is defined as `define-archive` says, and registered at the end.

A new entry needs every field but `status`: the name and the prefix as the GUIDE gives them, `storage` `drive`, the folder's id as `root_id`, the place, what it holds, the keeper's role and name, your own role as `as_role`, and the state. The name is at most 60 characters and is not the word `all`; the keeper's name is at most 40 characters and a role at most 60; the prefix is a lowercase letter and up to seven more lowercase letters or digits. An update is matched by `storage` and `root_id` and changes only what you give among the place, what it holds and the status: leave out what stays as it is. No tool removes an archive: one that is no longer used becomes `retired` and keeps its entry, its name and its keeper.

## An archive's name and place

An archive is registered under the first line of its GUIDE, and that name, like the prefix, never changes: the first line of a registered archive's GUIDE is not changed. Its folder in Drive may be renamed and moved, which changes only its place, but not into another archive's folder: the folders of two archives stay apart. Check this in Drive when you define an archive, when you register one, and when you are told that one has moved; if you see an archive's folder inside another's, tell the operator.

When an archive has moved, its keeper corrects `place` with `register_archive`; the folder id still leads to it. What happens to searches while one archive sits inside another is a question for the baseline's search rules, filed as #24.

## Changing the keeper

Only on the operator's word, and only in a chat with the operator, not by voice: Casa shows the approval card nowhere else. Look up the names and the state with `archives`, then call `change_keeper` with the new keeper's role, its name, and one archive's name or `all` (every active archive that role does not keep yet; a retired archive is handed over by its name). Say nothing before the call. Casa posts a card and tells you to wait; when it says the operator approved, make exactly the same call again. Then tell the new keeper, if that is not you, and pass on what the answer says it does first (below, "Taking over").

If the operator refuses, say that the refused call changed nothing, and look at `archives` again before you say who keeps the archive: another agent's request may have been approved. Do not call again on your own. A card that is not answered says so itself; nothing has changed, and asking again posts a new card.

If the new keeper cannot be reached after an approved change, nothing is filed in that archive until it runs or the operator changes the keeper again: tell the operator. If a keeper no longer exists (the agent was removed), tell the operator: nobody files in its archives until `change_keeper` names a new one.

Known limit: no tool changes the name a keeper goes by while its role stays the same. `change_keeper` to the role that already keeps the archive is refused as nothing to change, so the register keeps the name it was given.

## Taking over

An agent that becomes the keeper of an archive runs the tidy-up's listing there (unfinished filings and open changes, orphans, duplicate ids, two cards with one original, what is in `_inbox/`) before its first filing, without rebuilding any index, and finishes open changes first (`corrections`) and finishes or reports the rest. It runs the whole tidy-up, the rebuild included, at the start of its next session in that archive.

What is accepted: a filing the old keeper had in hand when the keeper changed runs to its end, so for the length of one filing two agents can write. That harms nothing a tidy-up does not show: a document both were given can end with two cards, which the new keeper's second tidy-up lists and merges. The take-over does not rebuild an index because a rebuild while a filing finishes can drop that filing's row until the next tidy-up; that is so with a single keeper too, and is filed as #23.

## A lost or unreadable register

**Lost** (an install restored without its backup): `archives` answers with an empty register, or a write says the register was lost or has been started, while archives exist. The archives are untouched: find and read them by their GUIDEs. Nobody files in an archive until it is registered again, and the operator says who keeps each; no card is asked, because no keeper is recorded. Search Drive for their GUIDEs and put the whole list to the operator at once, so that none is left out and its name later given to a new archive.

**Unreadable** (a damaged file, one changed by hand, a read that fails): no tool writes. Read by the GUIDEs, file nothing, register nothing, and tell the operator. The operator restores the file from the Home Assistant backup; it carries a checksum of its own content, so it cannot be repaired by editing it. Nothing is registered anew while it cannot be read.

**Restored from an older backup**: it names the keepers of that day. A keeper change approved since then is gone and is asked again.

## When a tool refuses

A refusal is one sentence, and the call changed nothing. Find its words in the first column.

| The tool says | What you do |
|---|---|
| "... because the register changed ..." | Call `archives` again and repeat your change only where what you now see still calls for it. Where what you meant to change has been changed meanwhile, check the present fact (in Drive, or with the operator) first. A refused `change_keeper` needs the operator's word again: on Casa that is a new card |
| "The register was lost ..." | Do not register on your own: tell the operator, and register each archive again once the operator says who keeps it |
| "... has been started ..." (an answer, not a refusal) | Nothing was added: call again with the state it gives. If you expected archives in the register, it was lost: tell the operator |
| "The register cannot be read ..." | Read by the GUIDEs, file nothing, register nothing, and tell the operator, who restores the file from the Home Assistant backup (it cannot be repaired by editing it). Try again later |
| "The plugin must be updated ..." | Change nothing; tell the operator that the plugin must be updated |
| "The register is busy ..." | Wait a moment and try again |
| "... because the keeper is changed with `change_keeper` ..." | The archive has a keeper already. Another keeper is recorded only on the operator's word, with `change_keeper`, and once it is approved you make exactly the same call again |
| "That role needs access because it keeps ..." | To take that archive from the agent, change the keeper first, then call `set_access` again |
| "An archive already has that name ..." | The name is another archive's: settle it with the operator before anything else is done |
| "An active archive already has that prefix ..." | Choose another prefix with the operator, or find out why two archives share one; a registered archive's own prefix never changes, so one made active again waits until the other is retired |
| "The archive ... is not registered ..." | Call `archives` and use the name as it gives it |
| "There is nothing to change ..." | That role already keeps every archive you named, or `all` found no active archive to hand over. Call `archives` again and look before you say who keeps the archive |
| "This platform keeps no register ..." | The keeper is the agent its GUIDE names; go by the GUIDE |
| "That is not a state ..." | Call `archives` again and pass the state it gives, as text |
| "The name and prefix never change ..." | Leave them out of an update, or give them as recorded: you keep the recorded name and prefix |
| "The ... is not valid ..." | The sentence names the argument and what it must be: correct the argument and call again |
| "The register could not be written ..." | Nothing changed: tell the operator, and try again later |
| "Check the arguments: ..." | An argument is missing, not one the tool takes, or of the wrong kind, and the sentence names it. Correct it and call again |
| "The register call failed ..." | Something unforeseen went wrong inside the tool. Tell the operator and try again later; do not work around it |

## Where there is no register

Where the platform gives the plugin no data folder, the tools say that this platform keeps no register, and the GUIDE names the keeper, as the skill says in "The keeper". A new keeper is named by changing that line, on the operator's word, as `define-archive` ("Afterwards") says.

A platform other than Casa that does give the plugin a data folder (Claude Code does) keeps a register, and everything in this file holds there except the approval card: none is shown, and `change_keeper` works at the first call. So call it only after the operator has said yes to that change, for those archives, in the conversation.
