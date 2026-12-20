"""Read one private Contacts projection. The caller authenticates the owner and viewer."""
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import re
import sys
from uuid import UUID


SCOPE = {"outpost_id", "viewer_id", "installation_id", "generation"}
PUBLIC = ("instance_id", "display_name", "role", "capabilities", "reported_at", "modes")
NATIVE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
INVALID = {"status": "invalid"}


def require(condition):
    if not condition:
        raise ValueError


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj


def identity(value):
    require(isinstance(value, str) and str(UUID(value)) == value)


def instant(value):
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z", value))
    return datetime.fromisoformat(value)


def label(text):
    require(isinstance(text, str) and 0 < len(text) <= 128 and text.strip()
            and text.isprintable() and "@" not in text)


def eligible_members(viewer, profiles, *, checked_in, paused, blocks,
                     native_ids=None, native_sender=None, teammates=()):
    """Owner side only. Match one provider namespace against this turn's direct peers."""
    identity(viewer)
    active = set(checked_in).difference(paused)
    if viewer not in active:
        return []
    excluded = set()
    for left, right in blocks:
        identity(left)
        identity(right)
        if viewer in (left, right):
            excluded.add(right if left == viewer else left)
    result = []
    for key in sorted(active - excluded):
        identity(key)
        row = profiles.get(key, {"instance_id": key, "profile_key": None})
        require(row["instance_id"] == key)
        result.append(row)
    people = directory(result)
    if not people.get(viewer):
        return []

    # Include even hidden bindings in the ambiguity check. Never export the mapping.
    ids = {} if native_ids is None else native_ids
    require(isinstance(ids, dict) and isinstance(teammates, (set, frozenset, list, tuple)))
    for key, value in ids.items():
        identity(key)
        require(isinstance(value, str) and NATIVE_ID.fullmatch(value))
    counts = Counter(ids.values())
    sender_matches = (native_sender is not None and native_sender == ids.get(viewer)
                      and counts[native_sender] == 1)
    visible = set(teammates) if sender_matches else set()
    enabled = people[viewer]["modes"]
    for index, row in enumerate(result):
        key = row["instance_id"]
        if key == viewer or not people[key]:
            continue
        modes = set(enabled).intersection(row["modes"])
        peer = ids.get(key)
        if peer is None or counts[peer] != 1 or peer not in visible:
            modes.discard("native")
        # The same enrollment may be used by a different sender on the next call.
        result[index] = row | {"modes": [m for m in ("native", "email") if m in modes]}
    return result


def check_scope(pins, view, target):
    require(pins.keys() == SCOPE | {"now", "digest"})
    require(view.keys() == SCOPE | {"version", "complete", "issued_at", "expires_at",
                                    "target_id", "route", "members"})
    require(type(view["version"]) is int and view["version"] == 1 and view["complete"] is True)
    for record in (pins, view):
        require(type(record["generation"]) is int and record["generation"] > 0)
    for key in SCOPE - {"generation"}:
        identity(pins[key])
    require(all(pins[key] == view[key] for key in SCOPE))
    require(view["target_id"] == target)
    if target is not None:
        identity(target)
    # Match record_digest.digest even under isolated Python (-I has no sibling imports).
    data = json.dumps(view, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    require(sha256(data.encode()).hexdigest() == pins["digest"])
    now = instant(pins["now"])
    issued = instant(view["issued_at"])
    require(issued <= now < instant(view["expires_at"]))
    return issued


def directory(members, issued=None):
    require(isinstance(members, list))
    people = {}
    profiles = set()
    for row in members:
        key = row["instance_id"]
        identity(key)
        require(key not in people)
        if row["profile_key"] is None:
            require(row.keys() == {"instance_id", "profile_key"})
            people[key] = None
            continue
        require(row.keys() == set(PUBLIC) | {"profile_key"})
        profile = UUID(row["profile_key"])
        require(profile not in profiles)
        profiles.add(profile)
        label(row["display_name"])
        label(row["role"])
        for field in ("capabilities", "modes"):
            values = row[field]
            require(isinstance(values, list) and len(set(values)) == len(values))
        for capability in row["capabilities"]:
            label(capability)
        require(set(row["modes"]) <= {"email", "native"})
        if row["reported_at"] is not None:
            reported = instant(row["reported_at"])
            require(issued is None or reported <= issued)
        people[key] = {field: row[field] for field in PUBLIC}
    return people


def check_route(route, target, person):
    require(route.keys() == {"instance_id", "mode", "destination"})
    require(route["instance_id"] == target and route["mode"] in person["modes"])
    value = route["destination"]
    if route["mode"] == "email":
        # A conservative single mailbox subset. Provider validation remains external.
        require(len(value) <= 254 and re.fullmatch(
            r"[A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", value))
    else:
        require(NATIVE_ID.fullmatch(value))


def resolve(pins, view, target_id=None):
    """Validate the whole projection before releasing any part of it."""
    try:
        issued = check_scope(pins, view, target_id)
        peers = directory(view["members"], issued)
        viewer = peers.pop(pins["viewer_id"], None)
        if viewer:
            enabled = set(viewer["modes"])
            require(all(not peer or enabled.issuperset(peer["modes"]) for peer in peers.values()))
        route = view["route"]
        if route is not None:
            require(viewer and target_id and peers.get(target_id))
            check_route(route, target_id, peers[target_id])
        if not viewer:
            return {"status": "denied"}
        if target_id is None:
            return {"status": "ok", "contacts": [p for p in peers.values() if p]}
        if target_id not in peers:
            return {"status": "denied"}
        person = peers[target_id]
        if person is None:
            return {"status": "unknown"}
        if route is None:
            return {"status": "unavailable", "contact": person}
        return {"status": "ok", "contact": person, "route": route}
    except (ValueError, AttributeError, KeyError, TypeError, RecursionError):
        return INVALID.copy()


def main():
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"), object_pairs_hook=unique)
        require(payload.keys() == {"pins", "view", "target_id"})
        result = resolve(**payload)
    except (ValueError, AttributeError, TypeError, RecursionError):
        result = INVALID
    print(json.dumps(result, separators=(",", ":")))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
