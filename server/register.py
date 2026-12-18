"""Read the archive register and update archives, access and keepers under the register lock."""
import datetime

import register_store as store
from register_store import AGENT_NAME_MAX, ARCHIVE_NAME_MAX, ROLE_MAX, name_key, valid_text

HAND_ON = (
    "The steps for reading and filing are in the skill `archive`, and an agent that cannot "
    "load skills does not read or file from an archive and hands the question to an agent that can."
)
_NO_REGISTER = "This platform keeps no register, so the keeper is the agent the archive's GUIDE names."
_NEWER = "The plugin must be updated before you try again, as nothing can be changed until then."
_EMPTY = [
    "Read by the GUIDEs, file nothing and tell the operator through the agent you work for, if any.",
    "Offer any keeper the GUIDE names as a proposal only and register the archive with the keeper the operator names.",
]
_UNREADABLE = [
    "The register cannot be read, so read by the GUIDEs, file nothing and register nothing.",
    "Tell the operator and try again later.",
]
_FIELDS = ("name", "storage", "root_id", "place", "prefix", "holds", "keeper_role", "keeper_name", "status")


def today() -> str:
    return datetime.date.today().isoformat()


def _limit(field, value, maximum):
    if not valid_text(value, maximum):
        raise store.RegisterError("invalid", f"The {field} argument is not valid, so give text of 1 to {maximum} characters.")


def _records(data, key):
    # A newer format may have kept only some of the lists and fields we know.
    items = data.get(key)
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _agent(agents, role):
    return next((agent for agent in agents if agent.get("role") == role), None)


def _view(entry, you):
    view = {field: entry.get(field) for field in _FIELDS}
    view["keeper"] = f"{view['keeper_name']} ({view['keeper_role']})"
    access = you["archives"]
    if view["keeper_role"] == you["role"]:
        view["yours"] = "keeper"
    elif not you["answered"] or access == "all" or (isinstance(access, list) and view["name"] in access):
        view["yours"] = "reader"
    else:
        view["yours"] = "not yours"
    return view


def _next(condition, you, entries, agents):
    steps = []
    role = you["role"]
    if not you["known"] and not any(a["keeper_role"] == role for a in entries):
        names = [a.get("name") for a in agents] + [a["keeper_name"] for a in entries]
        if any(isinstance(name, str) and name_key(name) == name_key(role) for name in names):
            steps.append("Pass your role as your platform names it, not the name you go by.")

    if condition == "newer":
        steps.append(_NEWER)
    elif condition == "empty":
        steps.extend(_EMPTY)
    elif not you["known"]:
        steps.extend([
            "Ask the operator whether you get all archives or only some.",
            "Ask whether you are to keep any of them.",
            "Record the answers with `set_access`.",
        ])
    elif not you["answered"] and any(a["yours"] != "keeper" for a in entries):
        steps.extend([
            "File in the archives you keep.",
            "Ask the operator whether you get all the other archives or only some.",
            "Record the answer with `set_access`.",
        ])
    return [*steps, HAND_ON]


def archives(as_role: str) -> dict:
    """List the register and the caller's next steps without taking the write lock."""
    _limit("as_role", as_role, ROLE_MAX)
    you = dict(role=as_role, known=False, archives=None, answered=False)
    result = dict(you=you, archives=[], agents=[])
    folder = store.folder()
    if folder is None:
        return dict(result, register="none", next=[_NO_REGISTER, HAND_ON])
    try:
        data = store.read(folder)
    except store.RegisterError as error:
        if error.kind != "unreadable":
            raise
        return dict(result, register="unreadable", next=[*_UNREADABLE, HAND_ON])
    if data is None:
        return dict(result, register="empty", state="0", next=[*_EMPTY, HAND_ON])

    agents = _records(data, "agents")
    agent = _agent(agents, as_role)
    if agent is not None:
        you.update(known=True, archives=agent.get("archives"), answered="set" in agent)
    entries = [_view(entry, you) for entry in _records(data, "archives")]
    condition = "ok" if entries else "empty"
    if data["register"] > store.KNOWN:
        condition = "newer"
    if all(key in data for key in ("generation", "revision", "access_revision")):
        result["state"] = store.state_of(data)
    return dict(result, register=condition, archives=entries, agents=agents,
                next=_next(condition, you, entries, agents))


def _start(folder, **fields):
    data = store.new_register()
    store.write(folder, data)
    return dict(state=store.state_of(data), started=True, **fields,
                note="The register was empty and has been started, so if you expected archives "
                     "it was lost and you should tell the operator, then call again with this state.")


def _check_state(data, state, *, check_access=False, approval=False):
    """Return the caller's access number, or None for a first write on 0."""
    if data is not None and data["register"] > store.KNOWN:
        raise store.RegisterError("newer", _NEWER)
    seen = store.parse_state(state)
    if data is None:
        if seen is None:
            return None
        raise store.RegisterError("lost", "The register was lost, so tell the operator and call `archives` again.")
    if (seen is None or seen[:2] != (data["generation"], data["revision"])
            or (check_access and seen[2] != data["access_revision"])):
        action = "call `archives` and ask again" if approval else "call `archives` again"
        raise store.RegisterError("stale", f"Your state is out of date because the register changed, so {action}.")
    return seen[2]


def _record_keeper(data, entry) -> bool:
    """Report whether access changed so the write can count it once per batch."""
    role, name = entry["keeper_role"], entry["name"]
    agent = _agent(data["agents"], role)
    if agent is None:
        data["agents"].append(dict(role=role, name=entry["keeper_name"], archives=[name]))
    elif agent["archives"] != "all" and name not in agent["archives"]:
        agent["archives"].append(name)
    else:
        return False
    return True


def _check_prefix(entries, prefix, current=None):
    if any(a is not current and a["status"] == "active" and a["prefix"] == prefix for a in entries):
        if current is not None:    # a registered archive's prefix never changes: it can only wait
            raise store.RegisterError("prefix_taken", "An active archive already has that prefix, so this archive "
                                                      "stays retired until that one is retired.")
        raise store.RegisterError("prefix_taken", "An active archive already has that prefix, so choose another.")


def _addition(entries, fields, day):
    missing = [key for key, value in fields.items()
               if key != "status" and not valid_text(value)]
    if missing:
        raise store.RegisterError("invalid", f"The addition is not valid, so give {', '.join(missing)}.")
    _limit("name", fields["name"], ARCHIVE_NAME_MAX)
    _limit("keeper_name", fields["keeper_name"], AGENT_NAME_MAX)
    _limit("keeper_role", fields["keeper_role"], ROLE_MAX)
    key = name_key(fields["name"])
    if key == "all":
        raise store.RegisterError("invalid", "The archive name is not valid, so choose a name other than all.")
    if not store.PREFIX.fullmatch(fields["prefix"]):
        raise store.RegisterError("invalid", "The prefix is not valid, so start it with a lowercase letter and use up to seven more lowercase letters or digits.")
    if any(name_key(a["name"]) == key for a in entries):
        raise store.RegisterError("name_taken", "An archive already has that name, so choose another.")
    _check_prefix(entries, fields["prefix"])
    return dict(fields, status=fields["status"] or "active", added=day, keeper_since=day)


def _update(entries, entry, fields):
    name, prefix = fields["name"], fields["prefix"]
    if (name is not None and (not isinstance(name, str) or name_key(name) != name_key(entry["name"])
                              or _named(entries, name) is not entry)) or (
        prefix is not None and prefix != entry["prefix"]
    ):
        raise store.RegisterError("fixed", "The name and prefix never change, so use the recorded ones.")
    if any(fields[k] is not None and fields[k] != entry[k] for k in ("keeper_role", "keeper_name")):
        raise store.RegisterError("keeper_fixed", "Nothing was changed, because the keeper is changed with `change_keeper`, on the operator's word.")
    for key in ("place", "holds"):
        if fields[key] is not None and not isinstance(fields[key], str):
            raise store.RegisterError("invalid", f"The {key} argument is not valid, so give text.")
    changed = [k for k in ("place", "holds", "status") if fields[k] is not None and fields[k] != entry.get(k)]
    if "status" in changed and fields["status"] == "active":
        _check_prefix(entries, entry["prefix"], entry)
    for key in changed:
        entry[key] = fields[key]
    return changed


def register_archive(*, name=None, storage, root_id, place=None, prefix=None, holds=None,
                     keeper_role=None, keeper_name=None, as_role, status=None, state) -> dict:
    """Start the register, add an archive, or update its place, contents or status."""
    folder = store.folder()
    if folder is None:
        raise store.RegisterError("no_register", _NO_REGISTER)
    with store.locked(folder):
        data = store.read(folder)
        access = _check_state(data, state)
        _limit("as_role", as_role, ROLE_MAX)
        if storage != store.STORAGE:
            raise store.RegisterError("invalid", "The storage is not valid, so use drive.")
        if not valid_text(root_id):
            raise store.RegisterError("invalid", "The root_id is not valid, so give the folder id as root_id.")
        if status is not None and status not in store.STATUSES:
            raise store.RegisterError("invalid", "The status is not valid, so give active or retired.")
        if data is None:
            return _start(folder, added=False, changed=[], archive=None)

        fields = dict(name=name, storage=storage, root_id=root_id, place=place, prefix=prefix,
                      holds=holds, keeper_role=keeper_role, keeper_name=keeper_name, status=status)
        entries = data["archives"]
        entry = next((a for a in entries if (a["storage"], a["root_id"]) == (storage, root_id)), None)
        added = entry is None
        day = today()
        if added:
            entry = _addition(entries, fields, day)
            entries.append(entry)
            if _record_keeper(data, entry):
                data["access_revision"] += 1
            changed = []
            note = "The archive was added."
            what = f"added {entry['name']}"
        else:
            changed = _update(entries, entry, fields)
            note = "The archive was updated." if changed else "Nothing changed."
            what = f"changed {', '.join(changed)} for {entry['name']}"
        if added or changed:
            data["revision"] += 1
            data["changes"].append(dict(on=day, what=what, by=as_role))
            store.write(folder, data)
        return dict(state=store.state_of(dict(data, access_revision=access)), started=False,
                    added=added, changed=changed, archive=entry, note=note)


def _named(entries, name):
    # A Unicode update can make formerly distinct names fold together.
    exact = name.strip()
    for entry in entries:
        if entry["name"].strip() == exact:
            return entry
    key = name_key(name)
    matches = [entry for entry in entries if name_key(entry["name"]) == key]
    if len(matches) == 1:
        return matches[0]
    raise store.RegisterError("unknown_archive", f"The archive {name!r} is not registered, so call `archives` and use a listed name.")


def _access_list(entries, current, give, take):
    give_all = any(name_key(name) == "all" for name in give)
    if give_all and len(give) != 1:
        raise store.RegisterError("invalid", "The give list is not valid, so give all on its own or list archive names.")
    if give_all:
        current = "all"
    else:
        additions = [_named(entries, name)["name"] for name in give]
        if current != "all":
            current = list(dict.fromkeys([*current, *additions]))
    if not take:
        return current
    removed = {_named(entries, name)["name"] for name in take}
    if current == "all":
        current = [entry["name"] for entry in entries]
    return [name for name in current if name not in removed]


def set_access(*, role, name, give: list[str] | None = None, take: list[str] | None = None,
               as_role, state) -> dict:
    """Record the operator's access answer against the full state the caller saw."""
    folder = store.folder()
    if folder is None:
        raise store.RegisterError("no_register", _NO_REGISTER)
    with store.locked(folder):
        data = store.read(folder)
        _check_state(data, state, check_access=True)
        _limit("role", role, ROLE_MAX)
        _limit("as_role", as_role, ROLE_MAX)
        _limit("name", name, AGENT_NAME_MAX)
        for field, names in (("give", give), ("take", take)):
            if names is not None and (not isinstance(names, list) or
                                      not all(valid_text(n) for n in names)):
                raise store.RegisterError("invalid", f"The {field} argument is not valid, so give a list of archive names.")
        if data is None:
            return _start(folder, agent=None)

        agent = _agent(data["agents"], role)
        current = agent["archives"] if agent else []
        access = _access_list(data["archives"], current, give or [], take or [])
        if access != "all":
            for entry in data["archives"]:
                if entry["keeper_role"] == role and entry["name"] not in access:
                    raise store.RegisterError("keeps", f"That role needs access because it keeps {entry['name']}, "
                                              "so use `change_keeper` first.")
        day = today()
        if agent is None:
            agent = dict(role=role)
            data["agents"].append(agent)
        agent.update(name=name, archives=access, set=day)
        data["access_revision"] += 1
        data["changes"].append(dict(on=day, what=f"set access for {role}", by=as_role))
        store.write(folder, data)
        return dict(state=store.state_of(data), started=False, agent=agent, note="The access answer was recorded.")


def change_keeper(keeper_role, keeper_name, archive, state) -> dict:
    """Apply one approval to the named archive or all active archives in one write."""
    folder = store.folder()
    if folder is None:
        raise store.RegisterError("no_register", _NO_REGISTER)
    with store.locked(folder):
        data = store.read(folder)
        access = _check_state(data, state, approval=True)
        _limit("keeper_role", keeper_role, ROLE_MAX)
        _limit("keeper_name", keeper_name, AGENT_NAME_MAX)
        _limit("archive", archive, ARCHIVE_NAME_MAX)
        if data is None:
            return _start(folder, changed=[], first=None, next=None)

        if name_key(archive) == "all":
            candidates = [a for a in data["archives"] if a["status"] == "active"]
        else:
            candidates = [_named(data["archives"], archive)]
        entries = [a for a in candidates if a["keeper_role"] != keeper_role]
        if not entries:
            raise store.RegisterError("nothing_to_change", "There is nothing to change, so call `archives` to check the keepers.")

        day = today()
        access_changed = False
        for entry in entries:
            what = f"keeper of {entry['name']}: {entry['keeper_role']} to {keeper_role} (approved)"
            data["changes"].append(dict(on=day, what=what, by="operator approval"))
            entry.update(keeper_role=keeper_role, keeper_name=keeper_name, keeper_since=day)
            if _record_keeper(data, entry):
                access_changed = True
        if access_changed:
            data["access_revision"] += 1
        data["revision"] += 1
        store.write(folder, data)
        return dict(state=store.state_of(dict(data, access_revision=access)), started=False,
                    changed=[entry["name"] for entry in entries],
                    first="In each archive, run the tidy-up listing without rebuilding any index and finish "
                          "what it lists before your first filing, then run the whole tidy-up including the "
                          "rebuild at the start of your next session there.",
                    next=f"If you are not {keeper_role}, tell {keeper_name} now that it keeps every archive in "
                         f"`changed` and pass `first` on to it; if you are, do `first` in every one of them yourself.",
                    note="The keeper was changed.")
