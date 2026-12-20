"""Offline Contacts checks. Only the owner-side fixture sees the whole enrollment."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from uuid import UUID
import zipfile

from installed import digest, initialize, recover, reserve
from personal import assess, load, message_key
from scripts import package_skill as pack
from skills.outpost.scripts.contacts import eligible_members, resolve


def uid(i):
    return str(UUID(int=i))


A, B, C, D, E = PEOPLE = tuple(map(uid, range(1, 6)))
NOW = "2026-12-19T12:00:00.000Z"
END = "2026-12-19T13:00:00.000Z"


class Contacts(unittest.TestCase):
    def setUp(self):
        self.members = {
            person: dict(instance_id=person, profile_key=uid(100+i), display_name="Sam",
                         role="Reviewer", capabilities=["Design"], reported_at=None, modes=["email"])
            for i, person in enumerate(PEOPLE)}
        self.mail = dict(zip(PEOPLE, ["a@example.org", "b@example.org", "c@example.org",
                                     "d@example.org", "e@example.org"]))
        self.checked_in = set(PEOPLE)
        self.blocked = set()
        self.paused = set()
        self.generation = 1

    def inputs(self, viewer=A, target=None, **discovery):
        # One current owner enrollment. No pair allowlist or project visibility implied.
        scope = dict(outpost_id=uid(20), viewer_id=viewer, installation_id=uid(30+PEOPLE.index(viewer)),
                     generation=self.generation)
        members = eligible_members(viewer, self.members, checked_in=self.checked_in,
                                   paused=self.paused, blocks=self.blocked, **discovery)
        view = dict(scope, version=1, issued_at=NOW, expires_at=END, complete=True,
                    members=deepcopy(members), target_id=target, route=None)
        selected = next((p for p in members if p["instance_id"] == target and p["profile_key"]), None)
        if target != viewer and selected and selected["modes"]:
            mode = selected["modes"][0]
            destination = discovery["native_ids"][target] if mode == "native" else self.mail.get(target)
            if destination:
                view["route"] = dict(instance_id=target, mode=mode, destination=destination)
        return dict(scope, now=NOW, digest=digest(view)), view

    def test_twenty_directions_without_project_authority(self):
        for viewer in PEOPLE:
            listing = resolve(*self.inputs(viewer))
            self.assertNotIn("@", json.dumps(listing))
            self.assertNotIn("profile_key", json.dumps(listing))
            self.assertNotIn("project", json.dumps(listing))
            self.assertEqual([p["instance_id"] for p in listing["contacts"]],
                             [k for k in PEOPLE if k != viewer])
            for person in listing["contacts"]:
                target = person["instance_id"]
                match = resolve(*self.inputs(viewer, target), target)
                self.assertEqual(match["route"]["destination"], self.mail[target])
                self.assertIsNone(person["reported_at"])
        self.assertEqual(resolve(*self.inputs(A, A), A), {"status": "denied"})
        self.assertEqual(resolve(*self.inputs(), "Sam"), {"status": "invalid"})

    def test_refresh_and_withdrawal(self):
        before = [self.inputs(v, B) for v in (A, C)]
        self.generation += 1
        self.mail[B] = "changed@example.org"
        for viewer, (_, old) in zip((A, C), before):
            pins, fresh = self.inputs(viewer, B)
            self.assertEqual(resolve(pins, fresh, B)["route"]["destination"], self.mail[B])
            self.assertEqual(resolve(pins, old, B), {"status": "invalid"})
        self.blocked.add((B, A))
        for x, y in [(A, B), (B, A)]:
            self.assertEqual(resolve(*self.inputs(x, y), y), {"status": "denied"})
        self.assertEqual(resolve(*self.inputs(C, B), B)["status"], "ok")
        self.paused.add(B)
        self.assertEqual(resolve(*self.inputs(C, B), B)["status"], "denied")
        self.assertEqual(resolve(*self.inputs(B), None)["status"], "denied")

    def test_legacy_foreign_departed_and_native(self):
        self.checked_in.remove(E)
        self.members[uid(65)] = self.members[E] | dict(instance_id=uid(65))
        for missing in (E, uid(65)):
            self.assertEqual(resolve(*self.inputs(A, missing), missing), {"status": "denied"})
        self.members[A]["modes"] = self.members[B]["modes"] = ["native"]
        pins, view = self.inputs(A, B, native_ids={A: "bot-a", B: uid(372)},
                                 native_sender="bot-a", teammates={uid(372)})
        self.assertEqual(resolve(pins, view, B)["route"],
                         dict(instance_id=B, mode="native", destination=uid(372)))
        view["route"]["destination"] = "https://example.org"
        self.assertEqual(resolve(pins | dict(digest=digest(view)), view, B), {"status": "invalid"})

    def test_modes_are_specific_to_this_sender_and_conversation(self):
        for key in (B, C, D):
            self.members[key]["modes"] = ["email", "native"]
        before = deepcopy(self.members)
        ids = {B: "bot-b", C: "bot-c", D: "bot-d"}

        def listed(viewer, **evidence):
            result = resolve(*self.inputs(viewer, **evidence))
            self.assertNotIn("bot-", json.dumps(result))
            return {p["instance_id"]: p["modes"] for p in result["contacts"]}

        self.assertEqual(listed(A)[B], ["email"])
        self.assertEqual(listed(B)[C], ["email"])
        here = dict(native_ids=ids, native_sender="bot-b", teammates={"bot-c"})
        self.assertEqual(listed(B, **here)[C], ["native", "email"])
        self.assertEqual(listed(B, **here)[D], ["email"])
        pins, view = self.inputs(B, C, **here)
        self.assertEqual(resolve(pins, view, C)["route"],
                         dict(instance_id=C, mode="native", destination="bot-c"))
        fresh, _ = self.inputs(B, C, **(here | {"teammates": set()}))
        self.assertEqual(resolve(fresh, view, C), {"status": "invalid"})
        self.assertEqual(listed(C, native_ids=ids, native_sender="bot-c", teammates=set())[B],
                         ["email"])
        self.assertEqual(listed(C, native_ids=ids, native_sender="bot-c", teammates={"bot-b"})[B],
                         ["native", "email"])
        self.assertEqual(self.members, before)
        self.blocked.add((C, B))
        self.assertNotIn(C, listed(B, **here))

    def test_native_modes_require_current_unique_bindings(self):
        for key in (B, C, D):
            self.members[key]["modes"] = ["native"]
        ids = {B: "bot-b", C: "bot-c"}
        for bindings, sender, visible in [
                (ids, "bot-d", {"bot-c"}), (ids, "bot-b", set()),
                (ids | {D: "bot-c"}, "bot-b", {"bot-c"}),
                (ids | {D: "bot-b"}, "bot-b", {"bot-c"}),
                ({B: "bot-b"}, "bot-b", {"bot-c"})]:
            pins, view = self.inputs(B, C, native_ids=bindings, native_sender=sender,
                                     teammates=visible)
            self.assertEqual(resolve(pins, view, C)["status"], "unavailable")
            view["route"] = dict(instance_id=C, mode="native", destination="bot-c")
            self.assertEqual(resolve(pins | dict(digest=digest(view)), view, C), {"status": "invalid"})

    def test_view_cannot_offer_a_mode_the_sender_lacks(self):
        pins, view = self.inputs(A, B)
        view["members"][1]["modes"].append("native")
        view["route"] = dict(instance_id=B, mode="native", destination="bot-b")
        self.assertEqual(resolve(pins | dict(digest=digest(view)), view, B), {"status": "invalid"})

    def test_wrong_sibling_tamper_and_time(self):
        pins, view = self.inputs(A, B)
        for change in [dict(viewer_id=C), dict(installation_id=uid(99)), dict(outpost_id=uid(99)),
                       dict(now=None), dict(now=END), dict(now="2026-12-19T11:59:59.999Z"),
                       dict(generation=True), dict(digest="")]:
            self.assertEqual(resolve(pins | change, view, B), {"status": "invalid"})
        self.assertEqual(resolve(pins, view, C), {"status": "invalid"})
        view["route"]["destination"] = "other@example.org"
        self.assertEqual(resolve(pins, view, B), {"status": "invalid"})

    def test_even_correctly_pinned_malformed_views_fail_closed(self):
        pins, view = self.inputs(A, B)
        members = view["members"]
        for change in [dict(version=True), dict(complete=False), dict(extra="secret"), dict(issued_at=None),
                       dict(members=members + [members[1]]), dict(target_id=None),
                       dict(route=view["route"] | {"instance_id": C}),
                       dict(route=view["route"] | {"destination": "a@example.org,b@example.org"}),
                       dict(route=view["route"] | {"destination": "a@example.org\ncc: c@example.org"})]:
            bad = view | change
            self.assertEqual(resolve(pins | dict(digest=digest(bad)), bad, bad["target_id"]),
                             {"status": "invalid"})
        for change in [dict(profile_key=self.members[B]["profile_key"].replace("-", "").upper()),
                       dict(role=self.mail[C]), dict(modes=["email", "email"]), dict(project_id=uid(55))]:
            bad = deepcopy(view)
            bad["members"][2].update(change)
            self.assertEqual(resolve(pins | dict(digest=digest(bad)), bad, B), {"status": "invalid"})
            with self.assertRaises(ValueError):
                eligible_members(A, self.members | {C: bad["members"][2]}, checked_in=self.checked_in,
                                 paused=set(), blocks=set())

    def test_route_requires_present_viewer_and_distinct_complete_target(self):
        pins, view = self.inputs(A, B)
        for missing in (A, B):
            for absent in (True, False):
                bad = deepcopy(view)
                bad["members"] = [p for p in bad["members"] if p["instance_id"] != missing]
                if not absent:
                    bad["members"].append(dict(instance_id=missing, profile_key=None))
                self.assertEqual(resolve(pins | dict(digest=digest(bad)), bad, B), {"status": "invalid"})
        for target in (None, A):
            bad = dict(view, target_id=target)
            self.assertEqual(resolve(pins | dict(digest=digest(bad)), bad, target), {"status": "invalid"})

    def test_missing_profile_or_route_is_local(self):
        del self.members[C]
        self.mail[D] = None
        self.assertEqual(resolve(*self.inputs(A, B), B)["status"], "ok")
        self.assertEqual(resolve(*self.inputs(A, C), C), {"status": "unknown"})
        self.assertEqual(resolve(*self.inputs(A, D), D)["status"], "unavailable")
        self.assertEqual(len(resolve(*self.inputs())["contacts"]), 3)

    def test_isolated_walkthrough_from_documented_inputs(self):
        text = (pack.ROOT / "docs/setup/contacts.md").read_text()
        data, listing, route, exact = [json.loads(s.split("\n```")[0])
                                       for s in text.split("```json\n")[1:]]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with zipfile.ZipFile(io.BytesIO(pack.build())) as archive:
                archive.extractall(root / "installed")
            helper = root / "installed/skills/outpost/scripts/contacts.py"
            def run(raw, expected, code=0):
                result = subprocess.run([sys.executable, "-I", "-B", helper], input=raw, text=True,
                                        cwd=root, capture_output=True, timeout=5)
                self.assertEqual((result.returncode, result.stderr), (code, ""))
                self.assertEqual(json.loads(result.stdout), expected)
            original = list(root.rglob("*"))
            run(json.dumps(data), listing)
            chosen = listing["contacts"][0]["instance_id"]
            data["target_id"] = data["view"]["target_id"] = chosen
            data["view"]["route"] = route
            data["pins"]["digest"] = re.search(r"`pins.digest` to `([a-f0-9]{64})`", text)[1]
            run(json.dumps(data), exact)
            run('{"route":null,"route":"private@example.org"}', {"status": "invalid"}, 1)
            data["pins"]["viewer_id"] = C
            run(json.dumps(data), {"status": "invalid"}, 1)
            self.assertCountEqual(original, root.rglob("*"))

    def test_project_continuity_requires_shared_evidence(self):
        doc = load("personal.fixture.json")
        q, reply = doc["messages"][-2:]
        originals = {message_key(doc, m): digest(m) for m in (q, reply)}
        scope = doc["outpost_id"], doc["project_id"]
        policy = {(*scope, q["sender_id"], "question"): ("declared", None),
                  (*scope, reply["sender_id"], "reply"): ("signed", "fixture-key"),
                  (*scope, q["sender_id"], "receive"): True, (*scope, reply["sender_id"], "receive"): True}

        def recovered(snapshot, grants):
            levels = assess(snapshot, grants, lambda key, *_: key == "fixture-key", originals)
            pickup = any(o["message_id"] == q["message_id"] and o["reporter_id"] == reply["sender_id"]
                         and o["revision"] == q["revision"] for o in snapshot["observations"])
            return (levels.get(q["message_id"]) == "declared" and pickup
                    and levels.get(reply["message_id"]) == "signed" and reply["parent_id"] == q["message_id"])

        # The exact same pair can exchange a greeting while their project grants are disjoint.
        a, b = q["sender_id"], q["recipient_id"]
        pins, view = self.inputs(A, B)
        view.update(outpost_id=scope[0], viewer_id=a, target_id=b, members=[
            {field: person[field] for field in ("instance_id", "display_name", "role",
                                                "capabilities", "reported_at")}
            | dict(profile_key=uid(200+i), modes=["native"])
            for i, person in enumerate(doc["participants"])])
        view["route"] = dict(instance_id=b, mode="native", destination=uid(372))
        pins.update(outpost_id=scope[0], viewer_id=a, digest=digest(view))
        self.assertEqual(resolve(pins, view, b)["status"], "ok")
        separate_projects = {(outpost, project if actor == a else uid(800), actor, purpose): grant
                             for (outpost, project, actor, purpose), grant in policy.items()}
        self.assertFalse(recovered(doc, separate_projects))
        self.assertFalse(recovered(doc, {}))
        self.assertTrue(recovered(load("personal.fixture.json"), policy))
        self.assertFalse(recovered(dict(doc, observations=[]), policy))
        self.assertFalse(recovered(dict(doc, messages=doc["messages"][:-1]), policy))

    def test_selected_instance_survives_restart(self):
        chosen = resolve(*self.inputs())["contacts"][0]["instance_id"]
        route = resolve(*self.inputs(A, chosen), chosen)["route"]
        saved = json.dumps(dict(sender=A, target=chosen, request=uid(200), route=route,
                                purpose="hello", expiry=END))
        answer = dict(sender=B, recipient=A, parent=uid(200), purpose="hello", forwarded=False,
                      native_sender=route["destination"])
        def recognizes(event, now=NOW, original=None):
            original = original or json.loads(saved)
            target = original["target"]
            current = resolve(*self.inputs(original["sender"], target), target)
            return (now < original["expiry"] and current.get("route") == original["route"]
                    and event == dict(sender=target, recipient=original["sender"], parent=original["request"],
                                      purpose=original["purpose"], forwarded=False,
                                      native_sender=original["route"]["destination"]))
        for change in [dict(sender=C), dict(parent=uid(222)), dict(forwarded=True),
                       dict(native_sender=self.mail[C]), dict(recipient=C)]:
            self.assertFalse(recognizes(answer | change))
        # The operator's private record survives both types of session. Reading a
        # matching reply again must not generate a second notification or send.
        with TemporaryDirectory() as folder:
            record = Path(folder) / "request.json"
            record.write_text(saved)
            def fresh_session(event, native_id):
                state = json.loads(record.read_text())
                if "answer" in state or not recognizes(event, original=state):
                    return None
                state["answer"] = native_id
                record.write_text(json.dumps(state))
                return native_id
            self.assertIsNone(fresh_session(answer | dict(sender=C), uid(299)))
            self.assertEqual(fresh_session(answer, uid(300)), uid(300))
            committed = record.read_bytes()
            self.assertIsNone(fresh_session(answer, uid(300)))
            self.assertIsNone(fresh_session(answer, uid(301)))
            self.assertEqual(record.read_bytes(), committed)
        self.assertFalse(recognizes(answer, END))
        self.generation += 1
        self.mail[B] = self.mail[C]
        self.assertFalse(recognizes(answer))


class SubmissionRehearsal(unittest.TestCase):
    """Exercise the shipped reservation primitive. No provider calls or delivery authority."""

    def test_competing_handlers_recovery_and_withdrawal(self):
        for kind in ("request", "answer"):
            for interruption in ("none", "withdraw", "cutoff", "crash", "lost_response"):
                with self.subTest(kind=kind, interruption=interruption), TemporaryDirectory() as folder:
                    self.exercise(Path(folder), kind, interruption)

    def exercise(self, root, kind, interruption):
        journal = root / "attempts"
        initialize(journal)
        step = (uid(20), A, B, uid(200), kind)
        sender, recipient = (A, B) if kind == "request" else (B, A)
        original = {"id": uid(200), "text": "Hello"}
        intent = dict(sender=sender, recipient=recipient, route=uid(60), generation=1,
                      expiry=END, body="Hello" if kind == "request" else "Hi", purpose="hello")
        evidence = root / "independent"
        calls = []
        provider = root / "native-record"

        def witness(key, value, *, create):
            record = json.dumps([key, value])
            if create:
                try:
                    with evidence.open("x") as out:
                        out.write(record)
                except FileExistsError:
                    return False
            return evidence.exists() and evidence.read_text() == record

        def visit(problem, wanted=intent):
            if reserve(journal, step, original, wanted, sender, witness) is not True:
                return
            if problem == "crash" or recover(journal, step, original, witness) != (wanted, sender):
                return
            allowed = problem != "withdraw"
            now = END if problem == "cutoff" else NOW
            if not allowed or now >= wanted["expiry"]:
                return
            calls.append(deepcopy(wanted))
            with provider.open("x") as out:
                json.dump(dict(step=step, intent=wanted), out)
            if problem != "lost_response":
                return "accepted"

        def inspect(*, allowed, readback):
            if not allowed:
                return "withdrawn"
            saved = recover(journal, step, original, witness)
            if saved != (intent, sender) or readback() != dict(step=list(step), intent=intent):
                return "unresolved"
            return "confirmed"

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(visit, [interruption] * 3))
        expected = [intent] if interruption in ("none", "lost_response") else []
        self.assertEqual(calls, expected)
        self.assertEqual(results.count("accepted"), int(interruption == "none"))
        for _ in range(2):
            visit("none")
            self.assertEqual(recover(journal, step, original, witness), (intent, sender))
        for change in [dict(route=uid(61)), dict(generation=2), dict(body="changed")]:
            visit("none", intent | change)
        self.assertEqual(inspect(allowed=True, readback=lambda: None), "unresolved")
        if expected:
            # Only the provider can supply the missing result. The private
            # reservation survives restart even if that read is now forbidden.
            def native_record():
                return json.loads(provider.read_text())
            mismatched = native_record() | {"intent": intent | {"route": uid(99)}}
            self.assertEqual(inspect(allowed=True, readback=lambda: mismatched), "unresolved")
            self.assertEqual(inspect(allowed=True, readback=native_record), "confirmed")
            self.assertEqual(inspect(allowed=False, readback=lambda: self.fail("read after withdrawal")),
                             "withdrawn")
            self.assertEqual(calls, [intent])
        pin = evidence.read_text()
        evidence.unlink()
        if expected:
            self.assertEqual(inspect(allowed=True, readback=native_record), "unresolved")
        self.assertIsNone(recover(journal, step, original, witness))
        visit("none")
        evidence.write_text(pin)
        journal.unlink()
        initialize(journal)  # Simulate restoring an old, empty backup.
        visit("none")
        self.assertIsNone(recover(journal, step, original, witness))
        self.assertEqual(calls, expected)
