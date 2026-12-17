"""Read the archive register and record archives under the register lock."""
import datetime
import re

import register_store as store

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


def _name_key(name):
    return name.strip().casefold()


def _limit(field, value, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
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
        if any(isinstance(name, str) and _name_key(name) == _name_key(role) for name in names):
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
    _limit("as_role", as_role, 60)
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


def _check_state(data, state):
    """Return the caller's access number, or None for a first write on 0."""
    if data is not None and data["register"] > store.KNOWN:
        raise store.RegisterError("newer", _NEWER)
    seen = store.parse_state(state)
    if data is None:
        if seen is None:
            return None
        raise store.RegisterError("lost", "The register was lost, so tell the operator and call `archives` again.")
    if seen is None or seen[:2] != (data["generation"], data["revision"]):
        raise store.RegisterError("stale", "Your state is out of date because the register changed, so call `archives` again.")
    return seen[2]


def _record_keeper(data, entry):
    role, name = entry["keeper_role"], entry["name"]
    agent = _agent(data["agents"], role)
    if agent is None:
        data["agents"].append(dict(role=role, name=entry["keeper_name"], archives=[name]))
    elif agent["archives"] != "all" and name not in agent["archives"]:
        agent["archives"].append(name)
    else:
        return
    data["access_revision"] += 1


def _check_prefix(entries, prefix, current=None):
    if any(a is not current and a["status"] == "active" and a["prefix"] == prefix for a in entries):
        raise store.RegisterError("prefix_taken", "An active archive already has that prefix, so choose another.")


def _addition(entries, fields, day):
    missing = [key for key, value in fields.items()
               if key != "status" and (not isinstance(value, str) or not value.strip())]
    if missing:
        raise store.RegisterError("invalid", f"The addition is not valid, so give {', '.join(missing)}.")
    _limit("name", fields["name"], 60)
    _limit("keeper_name", fields["keeper_name"], 40)
    _limit("keeper_role", fields["keeper_role"], 60)
    key = _name_key(fields["name"])
    if key == "all":
        raise store.RegisterError("invalid", "The archive name is not valid, so choose a name other than all.")
    if not re.fullmatch(r"[a-z][a-z0-9]{0,7}", fields["prefix"]):
        raise store.RegisterError("invalid", "The prefix is not valid, so start it with a lowercase letter and use up to seven more lowercase letters or digits.")
    if any(_name_key(a["name"]) == key for a in entries):
        raise store.RegisterError("name_taken", "An archive already has that name, so choose another.")
    _check_prefix(entries, fields["prefix"])
    return dict(fields, status=fields["status"] or "active", added=day, keeper_since=day)


def _update(entries, entry, fields):
    name, prefix = fields["name"], fields["prefix"]
    if (name is not None and (not isinstance(name, str) or _name_key(name) != _name_key(entry["name"]))) or (
        prefix is not None and prefix != entry["prefix"]
    ):
        raise store.RegisterError("fixed", "The name and prefix never change, so use the recorded ones.")
    if any(fields[k] is not None and fields[k] != entry[k] for k in ("keeper_role", "keeper_name")):
        raise store.RegisterError("keeper_fixed", "Nothing was changed, because the keeper is changed with `change_keeper`, on the operator's word.")
    changed = [k for k in ("place", "holds", "status") if fields[k] is not None and fields[k] != entry[k]]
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
        _limit("as_role", as_role, 60)
        if storage != "drive":
            raise store.RegisterError("invalid", "The storage is not valid, so use drive.")
        if not isinstance(root_id, str) or not root_id.strip():
            raise store.RegisterError("invalid", "The root_id is not valid, so give the folder id as root_id.")
        if status not in (None, "active", "retired"):
            raise store.RegisterError("invalid", "The status is not valid, so give active or retired.")
        if data is None:
            data = store.new_register()
            store.write(folder, data)
            return dict(state=store.state_of(data), started=True, added=False, changed=[], archive=None,
                        note="The register was empty and has been started, so if you expected archives "
                             "it was lost and you should tell the operator, then call again with this state.")

        fields = dict(name=name, storage=storage, root_id=root_id, place=place, prefix=prefix,
                      holds=holds, keeper_role=keeper_role, keeper_name=keeper_name, status=status)
        entries = data["archives"]
        entry = next((a for a in entries if (a["storage"], a["root_id"]) == (storage, root_id)), None)
        added = entry is None
        day = today()
        if added:
            entry = _addition(entries, fields, day)
            entries.append(entry)
            _record_keeper(data, entry)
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
