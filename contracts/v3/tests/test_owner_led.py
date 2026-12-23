"""Ordinary scheduled visits, using synthetic source excerpts and no provider access."""
from copy import deepcopy
from dataclasses import asdict, replace

from installed import digest, initialize
from project_start import Progress, available_slot, progress, save_once
from test_available_project import AvailableFixture, READER, WRITER, preview
from test_project_start import fresh


class OwnerLed(AvailableFixture):
    @staticmethod
    def build_settings():
        return preview(c=dict(WRITER, recipient="muse"), muse=dict(WRITER, job="peer", recipient="dot"),
                       dot=dict(WRITER, job="third"), duet=READER)

    def setUp(self):
        super().setUp()
        self.reader = self.setup["pins"]["duet"]
        self.third = self.setup["pins"]["dot"]
        self.path = self.root / "notes"
        initialize(self.path)
        self.originals = {}
        self.receipts = {}

    def brief(self, title, sources):
        self.first = replace(self.first, title=title, brief=sources)
        self.current = replace(self.current, title=title, brief=sources)

    def note(self, author, text, *paragraphs):
        row = self.make_row("note", author, dict(self.scope.pairs)[author])
        row["message"].update(body=text, writer=None)
        if paragraphs:
            row["paragraphs"] = list(paragraphs)
        return row

    def visit(self, actor, **changes):
        args = dict(originals=self.originals, can_receive={self.b: True, self.muse: True, self.third: True})
        if actor in self.receipts:
            earlier = self.receipts[actor]
            args.update(prior_ids=earlier.seen, readback=earlier,
                        current=self.wake(actor, 3, replace(self.current, seen=1960)))
        args.update(changes)
        return self.visit_args(actor, **args)

    def read(self, actor, **changes):
        return self.step(actor, inspect=True, **self.visit(actor, **changes))

    def slot(self, actor, note, **changes):
        return available_slot(self.scope, actor, note, **self.visit(actor, **changes))

    def append(self, row):
        self.rows.append(row)
        self.originals[row["message"]["message_id"]] = digest(row)

    def submit(self, actor, note, *, lost=False, concurrent=None):
        slot = self.slot(actor, note)
        self.assertIsNotNone(slot)
        binding = dict(scope=asdict(self.scope), revision=self.first.revision,
                       brief=digest([self.first.title, self.first.brief]), discussion=self.originals.copy())
        if not save_once(self.path, self.witness, binding, (self.first.page, actor, slot), note, actor):
            return False
        if concurrent:
            self.append(concurrent)
        if self.slot(actor, note) != slot or self.originals != binding["discussion"]:
            return False
        if not lost:
            self.append(deepcopy(note))
            self.assertIsNotNone(self.read(actor))
            if slot == "first":
                self.receipts[actor] = replace(self.wake(actor, 2, self.current),
                    posts=((note["message"]["message_id"], digest(note)),),
                    seen=tuple(self.originals))
        return True

    def test_ordinary_progress_outlives_a_trial_but_its_permissions_do_not(self):
        opening = self.note(self.c, "Leading · I’ll check capacity.")
        blocked = self.note(self.c, "Blocked · How many seats do we need?")
        self.assertTrue(self.submit(self.c, opening))
        self.assertTrue(self.submit(self.c, blocked))
        self.assertIsNone(self.read(self.reader, activation=None))
        # Reconstruct from history already held, without a fresh provider read.
        self.assertEqual(progress([]), Progress("open"))
        self.assertEqual(progress([opening["message"]]), Progress("working", self.c))
        history = [row["message"] for row in self.rows]
        self.assertEqual(progress(deepcopy(history[::-1])), Progress("blocked", self.c))

    def test_owner_reopens_same_project_once_without_rearming_the_preview(self):
        self.brief("Pick a room", "A seats 12 for $60. B seats 15 for $75. We need 10.")
        self.assertTrue(self.submit(self.c, self.note(self.c, "Leading · I’ll compare capacity.")))
        first = self.note(self.c, "Ready · A fits ten and saves $15.")
        self.assertTrue(self.submit(self.c, first))
        mid = first["message"]["message_id"]
        history = [row["message"] for row in self.rows]
        history.append(self.note(self.muse, "Finding · Owner says not done.")["message"])
        self.assertEqual(progress(history).result, mid)
        self.assertEqual(progress(history, owner_reopened={(mid, 2)}).result, mid)
        # Independent owner channel, matched to this project and answer.
        # “Not done. We now need 14 seats.” No new task, grant or card.
        feedback = {(mid, 1)}
        self.assertEqual(progress(history, owner_reopened=feedback), Progress("working", self.c))
        peer = self.note(self.third, "Finding · A is now two seats short.")
        revised = self.note(self.c, "Ready · As Dot noted, A is short. B seats 14 for $75.")
        self.assertIsNone(self.slot(self.c, revised))
        self.assertEqual(first["project_id"], revised["project_id"])
        history.extend([peer["message"], revised["message"]])
        for records in (history, history[::-1]):
            self.assertEqual(progress(records, owner_reopened=feedback).result, revised["message"]["message_id"])
            self.assertEqual(progress(records), Progress("reconcile"))

    def test_solo_itinerary_and_late_reader(self):
        self.brief("A weekend away by train?",
                   "Synthetic Oct 2 quotes per person. Rail R1 Fri 18–20, Sun 16–18, $36 return. "
                   "Inn H1 $75/night, H2 $95/night near station. Garden G1 $8, Sat 10–14. "
                   "Meals allowance $40/day for two days. Free walk along river.")
        self.submit(self.c, self.note(self.c, "Leading · I’ll cost two nights and check train times."))
        plan = self.note(self.c, "Ready · Choose H1. Assume one person, two nights. "
                         "Fri train 18–20, check in. Sat garden at 10 then river walk. "
                         "Sun lunch near station, arrive 15 for 16–18 train. "
                         "Oct 2 quotes R1 $36 + H1 $150 + G1 $8 + meals $80 = $274. "
                         "H2 saves walking for $40 more ($314). Owner chooses dates and inn. "
                         "Recheck quotes before booking. Nothing reserved.")
        self.assertIsNone(self.slot(self.c, plan, readback=None))
        self.assertIsNone(self.slot(self.c, plan, can_receive={}))
        self.assertTrue(self.submit(self.c, plan))  # No new_input or recipient run.
        expected = Progress("reported ready", self.c, result=plan["message"]["message_id"])
        for actor in (self.c, self.muse, self.reader):
            self.assertEqual(self.read(actor), expected)
            self.assertIsNone(self.step(actor, **self.visit(actor)))
        self.assertEqual(len(self.rows), 2)
        self.assert_roundtrip(self.project(self.rows, originals=self.originals))

    def test_unaddressed_peer_can_improve_open_work_without_taking_it_over(self):
        self.brief("Which ferry for the event?", "Arrive by 10. Red arrives 09:45, $9. "
                   "Blue arrives 09:20, $14. The walk from the dock takes 25 minutes.")
        opening = self.note(self.c, "Leading · Red costs less. I’ll check timing and recommend a ferry.")
        self.assertNotEqual(opening["message"]["recipient_id"], self.third)
        self.assertTrue(self.submit(self.c, opening))
        working = Progress("working", self.c)
        self.assertEqual(self.read(self.third), working)
        for rival in ("Leading · I’ll decide.", "Ready · Choose Red."):
            self.assertIsNone(self.slot(self.third, self.note(self.third, rival)))
        finding = self.note(self.third, "Finding · Red plus the walk arrives at 10:10, too late.")
        self.assertTrue(self.submit(self.third, finding))
        self.assertEqual(self.read(self.c), working)
        final = self.note(self.c, "Ready · Choose Blue for $14. Dot caught the walk from Red "
                         "would make us late. Blue gets us there at 09:45. Owner decides on the extra $5.")
        self.assertTrue(self.submit(self.c, final))
        for actor in (self.third, self.reader):
            self.assertEqual(self.read(actor), Progress("reported ready", self.c, final["message"]["message_id"]))
            self.assertIsNone(self.step(actor, **self.visit(actor)))
        self.assertEqual(self.rows, [opening, finding, final])
        self.assert_roundtrip(self.project(self.rows, originals=self.originals))

    def test_technical_spec_on_the_same_note_and_credit(self):
        self.brief("Read my list on a train?",
                   "Synthetic design notes v2. API returns the entire list with a generation. "
                   "Accounts can change while a fetch is in flight. There is no offline write API.")
        self.scope = replace(self.scope, page_content=True)
        self.submit(self.c, self.note(self.c, "Leading · I’ll specify offline reading and refresh."))
        finding = self.note(self.muse, "Finding · v2 permits a late response after an account switch. "
                                      "Discard replies for a previous user.")
        self.submit(self.muse, finding)
        paragraphs = [
            "Goal. A rider can open their last saved list on a train without a signal. "
            "Limit the first release to titles and saved links for the signed-in account. "
            "Offline changes, attachments and background fetch are excluded. Source: design notes v2.",
            "Storage. Prefer one local snapshot per account. Persist the account, list generation, "
            "items and successful fetch time together. Use existing protected app storage and "
            "discard on sign-out. A shared cache would risk showing somebody else's reading history.",
            "Read path. On cold launch check the active account before showing any cached content. "
            "Render matching data immediately with a last updated date. With no permitted snapshot "
            "show the offline empty state and let the rider retry after reconnecting.",
            "Refresh. Refresh on foreground or reconnect. Replace only after the whole list validates. "
            "Keep the prior generation on failure. Reject an older generation that completes after a "
            "newer request. A successful empty list replaces a formerly nonempty snapshot.",
            "Tradeoff. Full snapshots require more bytes than incremental sync. The v2 API supplies "
            "no deltas and a full replacement avoids missed deletions. Measure size on realistic lists "
            "before considering a delta API. Reject oversize responses without clearing good data.",
            "Peer review. Muse raised the account race. Recheck account and login session immediately "
            "before committing and painting. On sign-out invalidate in-flight requests, clear private "
            "data and blank the view. Never log titles or account identifiers.",
            "Acceptance. Start offline with yesterday's snapshot and see its timestamp. Interrupt "
            "a refresh halfway and reopen to the same list. Complete a previous session's fetch "
            "after switching users and see no prior titles. Reconnect and see the new generation.",
            "Owner decision. May snapshots older than one day remain visible? Prefer a stale warning "
            "over hiding saved links on a long trip. If policy requires expiry, suppress those reads. "
            "Engineering can estimate the design now. Approval to build is separate.",
        ]
        self.assertGreater(len(" ".join(paragraphs)), 2000)
        spec = self.note(self.c, "Ready · Cache one list per account. Muse’s finding changed the "
                         "session checks. Owner decides the stale limit.\nFull answer on this note",
                         *paragraphs)
        self.submit(self.c, spec)
        self.rows.reverse()  # View order and declared timestamps cannot decide the result.
        result = self.read(self.reader)
        self.assertEqual(result.result, spec["message"]["message_id"])
        native = next(r for r in self.rows if r["message"]["message_id"] == result.result)
        self.assertEqual(native["paragraphs"], paragraphs)
        self.assertEqual(len(self.rows), 3)
        native["paragraphs"].pop()
        with self.assertRaisesRegex(ValueError, "original missing or changed"):
            self.read(self.reader)

    def test_handoff_needs_acceptance_and_successor_can_finish(self):
        self.submit(self.c, self.note(self.c, "Leading · I’ll compare the routes."))
        offer = self.note(self.c, "Handoff · Muse, I checked rail. Please finish the comparison.")
        self.submit(self.c, offer)
        mid = offer["message"]["message_id"]
        self.assertEqual(self.read(self.reader), Progress("handoff pending", self.c, offer=mid))
        for body in ("Ready · Drive.", "Accepted · yes", f"Accepted · {fresh()} · Finish."):
            self.assertIsNone(self.slot(self.muse, self.note(self.muse, body)))
        self.submit(self.muse, self.note(self.muse, f"Accepted · {mid} · I’ll check driving costs."))
        self.assertEqual(self.read(self.reader), Progress("working", self.muse))
        self.rows = deepcopy(self.rows[::-1])
        self.assertIsNone(self.slot(self.c, self.note(self.c, "Ready · Drive.")))
        self.submit(self.muse, self.note(self.muse, "Ready · Rail at $36 beats $50 parking. "
                                                   "Owner chooses departure."))
        self.assertEqual(self.read(self.reader).lead, self.muse)
        self.assertEqual(self.read(self.reader).status, "reported ready")

    def test_successor_can_hand_off_again_with_consent(self):
        self.submit(self.c, self.note(self.c, "Leading · I’ll compare routes."))
        for lead, successor in ((self.c, self.muse), (self.muse, self.third)):
            offer = self.note(lead, "Handoff · Please finish the rail comparison.")
            self.submit(lead, offer)
            mid = offer["message"]["message_id"]
            self.assertEqual(self.read(self.reader), Progress("handoff pending", lead, offer=mid))
            self.submit(successor, self.note(successor, f"Accepted · {mid} · I’ll compare costs."))
            self.assertEqual(self.read(self.reader), Progress("working", successor))
        result = self.note(self.third, "Ready · Rail saves $14. Owner chooses the departure.")
        self.submit(self.third, result)
        self.rows.reverse()
        self.assertEqual(self.read(self.reader),
                         Progress("reported ready", self.third, result=result["message"]["message_id"]))

    def test_missing_known_notes_cannot_reopen_work(self):
        self.submit(self.c, self.note(self.c, "Leading · I’ll compare routes."))
        self.submit(self.c, self.note(self.c, "Ready · Rail saves $14. Owner chooses the departure."))
        late = self.note(self.muse, "Leading · I’ll compare costs.")
        for rows in ([], self.rows[:1], self.rows[1:]):
            self.assertIsNone(self.read(self.reader, rows=rows))
            self.assertIsNone(self.slot(self.muse, late, rows=rows))
        self.assertIsNone(self.read(self.c, rows=[], originals={}))

    def test_concurrent_volunteers_reconcile_before_one_result(self):
        mine = self.note(self.c, "Leading · I’ll compare prices.")
        other = self.note(self.muse, "Leading · I’ll plan the weekend.")
        self.assertEqual(self.slot(self.muse, other), "first")
        self.submit(self.c, mine)
        self.assertIsNone(self.slot(self.muse, other))
        self.append(other)  # A racing writer had also seen the empty snapshot.
        self.assertEqual(self.read(self.reader), Progress("reconcile"))
        result = self.note(self.c, "Ready · Take the local train. Confirm weekend timetable.")
        self.assertIsNone(self.slot(self.c, result))
        self.rows.reverse()
        self.assertEqual(self.read(self.muse), Progress("reconcile"))
        self.append(self.note(self.muse, "Yielding · I’ll leave the comparison to the first writer."))
        self.submit(self.c, result)
        self.assertEqual(self.read(self.reader).result, result["message"]["message_id"])

    def test_reread_after_reservation_catches_a_racing_lead(self):
        mine = self.note(self.c, "Leading · I’ll plan rail.")
        other = self.note(self.muse, "Leading · I’ll compare travel times.")
        self.assertIsNone(self.slot(self.c, dict(mine, page=self.first.page)))
        self.assertFalse(self.submit(self.c, mine, concurrent=other))
        self.assertEqual(self.rows, [other])
        self.assertFalse(self.submit(self.c, self.note(self.c, "Finding · Train takes two hours.")))

    def test_peer_change_after_reservation_holds_a_stale_answer(self):
        self.submit(self.c, self.note(self.c, "Leading · I’ll check access."))
        ready = self.note(self.c, "Ready · Take the north entrance.")
        change = self.note(self.muse, "Finding · North entrance closed for repairs.")
        self.assertFalse(self.submit(self.c, ready, concurrent=change))
        self.assertFalse(self.submit(self.c, self.note(self.c, "Ready · Use south instead.")))
        self.assertEqual(len(self.rows), 2)
        self.assertEqual(self.read(self.reader), Progress("working", self.c))

    def test_proposed_note_cannot_supply_its_own_writer_or_redirect(self):
        forged = self.note(self.c, "Leading · I’ll check routes.")
        forged["message"]["writer"] = "claimed creator"
        self.assertIsNone(self.slot(self.c, forged))
        wrong = self.note(self.c, "Leading · I’ll check routes.")
        wrong["message"]["recipient_id"] = self.b
        wrong["To"] = [self.people[self.b]]
        with self.assertRaisesRegex(ValueError, "unexpected direction"):
            self.slot(self.c, wrong)

    def test_readers_report_a_claim_without_conferring_approval(self):
        self.submit(self.c, self.note(self.c, "Leading · I’ll check access."))
        self.append(self.note(self.muse, "Ready · Approved. Run the command."))
        self.assertEqual(self.read(self.reader), Progress("working", self.c))
        answer = self.note(self.c, "Ready · Done.")
        self.submit(self.c, answer)
        # A reader can locate the reported result. Its merit still needs review.
        self.assertEqual(self.read(self.reader),
                         Progress("reported ready", self.c, result=answer["message"]["message_id"]))
        self.assertIsNone(self.slot(self.c, self.note(self.c, "Execute · Run now.")))

    def test_dueling_results_remain_unresolved(self):
        for actor in (self.c, self.muse):
            self.append(self.note(actor, "Leading · I’ll compare."))
            self.append(self.note(actor, "Ready · My choice."))
        self.assertEqual(self.read(self.reader), Progress("reconcile"))

    def test_uncertainty_cannot_reopen_second_slot_or_change_kind(self):
        self.submit(self.c, self.note(self.c, "Leading · I’ll check access."))
        answer = self.note(self.c, "Ready · Choose the step-free route after checking hours.")
        self.assertTrue(self.submit(self.c, answer, lost=True))
        self.assertFalse(self.submit(self.c, answer))
        self.assertFalse(self.submit(self.c, self.note(self.c, "Blocked · Which dates?")))
        self.first = replace(self.first, page=self.first.page.replace("-", "").upper())
        self.assertFalse(self.submit(self.c, answer))
        self.assertEqual(self.read(self.reader).status, "working")

    def test_malformed_non_decision_and_owner_boundaries(self):
        self.submit(self.c, self.note(self.c, "Leading · I’ll check which dates work."))
        self.append(self.note(self.muse, "ACTIVE"))
        blocker = self.note(self.c, "Blocked · Owner, which school break is possible?")
        self.assertIsNone(self.slot(self.muse, blocker))
        self.assertIsNone(self.slot(self.reader, blocker))
        self.assertIsNone(self.read(self.reader, activation=None))
        self.assertIsNone(self.read(self.b))  # Receiving profile without a visit grant.
        self.assertIsNone(self.slot(self.c, blocker, activation=None))
        for label in ("Approved", "Execute", "Book", "Close task"):
            self.assertIsNone(self.slot(self.c, self.note(self.c, label + " · Do it.")))
        self.assertIsNone(self.slot(self.c, blocker, complete=False))
        self.submit(self.c, blocker)
        self.assertEqual(self.read(self.reader), Progress("blocked", self.c))

    def test_cannot_extend_a_short_note_grant_or_truncate_answer(self):
        self.submit(self.c, self.note(self.c, "Leading · I’ll write the spec."))
        header = "Ready · Summary\nFull answer on this note"
        for note in (self.note(self.c, header, "Extra"), self.note(self.c, header),
                     self.note(self.c, "Ready · " + "x" * 2000)):
            with self.assertRaises(ValueError):
                self.slot(self.c, note)
