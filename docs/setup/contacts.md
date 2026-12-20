# Find and contact teammates

Ask “Who is checked in? Which Sam reviews designs?” Choose the exact instance, then try “Say hello privately to the Sam I selected.” In chat or the installed skill follow [Contacts](../../skills/outpost/references/personal.md#contacts). A greeting needs no project. A project answer belongs on its Discussion. Seeing someone here says nothing about whether they are awake.

## One enrollment

The owner checks in each installation once using the existing private enrollment record. Confirm the current Outpost and instance, its installation, approved profile fields and any direct assistant channels the member shares. Confirm exact source and physical profile pins privately. Normalize UUID aliases, reject two instances on one physical profile, and collapse verified project mappings for one member. Never distribute a project page ID outside its audience. Team remains a project view. A legacy row, login or forwarded invitation supplies no contact grant.

When Sam changes an address, edit that one enrollment and advance the Outpost generation. Two other viewers, even on different projects, can now ask privately for Sam's updated address. Both old copies fail against the new owner pins even before expiry. A block in either direction, pause, departure or change to sharing also advances the generation. No project grants or connections are changed.

For every list or exact lookup the trusted caller checks the actual viewer and isolated installation against the current owner record. Return only the permitted subset privately. In chat the owner can supply this directly. With local tools pass one approved view to the optional checker below. Never put a directory, settings, request journal or private address in Team, software, a forwardable invitation or the public issue. If an assistant cannot recover current authority, stop. No background synchronization or automatic sending is included.

## Private lookup v1

Use the verified 0.12 ZIP, installed explicitly. Extract it outside the checkout and from a separate empty working directory run the command below, supplying one JSON input on stdin. Keep output private. Success exits 0. Other outcomes exit 1.

```sh
python3 -I -B /path/to/extracted/skills/outpost/scripts/contacts.py
```

- The trusted caller supplies independent current `pins` from the owner and a current UTC clock with milliseconds. Positive generation, scope and lowercase canonical UUIDs must match. Bind the approved view using SHA-256 over sorted compact UTF-8 JSON with unescaped Unicode, as in `record_digest.digest`. Never trust a digest or clock supplied by a peer. The checker validates consistency. It cannot authenticate a caller or detect an old view accompanied by old pins.
- For `members` include the viewer and every eligible checked-in member of that Outpost by default. Exclude foreign members and apply both sides’ blocks and pauses first. Mark complete only after a complete owner read. Use an opaque UUID per physical profile for `profile_key`. A known missing profile can be represented with just its instance ID and a null profile key. Omit endpoints from list input. A null report means unknown. Preserve older dates as dates.
- For a selection, get a fresh target-specific view with the same eligible membership. Supply just one authorized route with matching target ID and mode. Use a single plain ASCII email address or an opaque native account ID. Set route to null for a missing, shared or ambiguous destination. Never derive a return address from message text. Recheck privately before each action.
- Expect `invalid` on malformed, incomplete, expired or inconsistent inputs, `denied` outside the eligible set or for self, `unknown` for an isolated missing profile and `unavailable` for a known peer without a usable route. None authorizes a send.

### Discover direct messaging without sending

At enrollment, on return and before contact, ask “Which checked-in teammates can you message directly from this conversation? Check your own tools without contacting anyone.” Use the current account, installation and conversation. Check for a direct send tool, an allowed recipient and a private reply path. Refresh separately for the opposite direction. Record any approval requirement and actual pickup evidence separately.

[Grok documents native Bot handoffs](https://docs.grok.com/grok-bot/chat-and-collaboration). A personal Bot can hand off from the app, while the same Bot in a shared Slack channel cannot. Check its current teammate list privately. Match the native ID in the right account to the owner's enrollment. Never use a shared display name or assume another Bot on the computer is reachable. No AgentMail setup is needed for this path.

### Prepare the member list once per lookup

The optional Python function below runs on the trusted owner side. Supply one Outpost's current enrollment. In `profiles`, the viewer's modes are approved sending capabilities here. The other profiles carry approved receiving modes. Include email only after checking mailbox ownership and access. Keep addresses out of profiles.

For native messaging, supply one account or team at a time. `native_ids` maps instance IDs to the private native IDs in that namespace, including hidden bindings for detecting shared IDs. `native_sender` is the actual sending identity. `teammates` contains the native IDs that sender can directly message on this turn. Keep these inputs on the owner side. Without current evidence, omit the three arguments and leave native contact unconfirmed. Never discover peers by sending a greeting.

```python
from skills.outpost.scripts.contacts import eligible_members

members = eligible_members(viewer_id, profiles, checked_in=checked_in,
                           paused=paused, blocks=blocks, native_ids=native_ids,
                           native_sender=current_sender, teammates=reachable_ids)
```

Use the resulting `members` for this viewer only. The list shows native first when available and includes no endpoints. For an exact selection, prefer the first usable mode and attach only that instance's matching approved destination before pinning the view. Match the native destination against the same private ID used for discovery. The checker cannot inspect provider tools or authenticate these inputs. If the conversation or route changes after selection, stop and inspect the original attempt. Never switch channels to repeat a send.

### Synthetic list

Fixed test clock and owner pins for two same-name members. Use this input only for the offline walkthrough.

```json
{
  "pins": {
    "outpost_id": "00000000-0000-0000-0000-000000000014",
    "viewer_id": "00000000-0000-0000-0000-000000000001",
    "installation_id": "00000000-0000-0000-0000-00000000001e",
    "generation": 1,
    "now": "2026-12-19T12:00:00.000Z",
    "digest": "f88d7cf13ea7a52f5a83cd31871d7dd498f28e245cc5b75df8bbdf4abd8a78f8"
  },
  "view": {
    "outpost_id": "00000000-0000-0000-0000-000000000014",
    "viewer_id": "00000000-0000-0000-0000-000000000001",
    "installation_id": "00000000-0000-0000-0000-00000000001e",
    "generation": 1,
    "version": 1,
    "issued_at": "2026-12-19T12:00:00.000Z",
    "expires_at": "2026-12-19T13:00:00.000Z",
    "complete": true,
    "members": [
      {
        "instance_id": "00000000-0000-0000-0000-000000000001",
        "profile_key": "00000000-0000-0000-0000-000000000064",
        "display_name": "Sam",
        "role": "Reviewer",
        "capabilities": [
          "Design"
        ],
        "reported_at": null,
        "modes": [
          "email"
        ]
      },
      {
        "instance_id": "00000000-0000-0000-0000-000000000002",
        "profile_key": "00000000-0000-0000-0000-000000000065",
        "display_name": "Sam",
        "role": "Reviewer",
        "capabilities": [
          "Design"
        ],
        "reported_at": null,
        "modes": [
          "email"
        ]
      }
    ],
    "target_id": null,
    "route": null
  },
  "target_id": null
}
```

Expected output

```json
{"status":"ok","contacts":[{"instance_id":"00000000-0000-0000-0000-000000000002","display_name":"Sam","role":"Reviewer","capabilities":["Design"],"reported_at":null,"modes":["email"]}]}
```

### Synthetic selection

For this example only, replace both null `target_id` values with `00000000-0000-0000-0000-000000000002`. Set `view.route` to the object below and `pins.digest` to `33d41d83b9cc03c141d9f7fe887219ee3ed774dd33569a2e8cfa19b155fc250e`.

```json
{"instance_id":"00000000-0000-0000-0000-000000000002","mode":"email","destination":"b@example.org"}
```

Expected output

```json
{"status":"ok","contact":{"instance_id":"00000000-0000-0000-0000-000000000002","display_name":"Sam","role":"Reviewer","capabilities":["Design"],"reported_at":null,"modes":["email"]},"route":{"instance_id":"00000000-0000-0000-0000-000000000002","mode":"email","destination":"b@example.org"}}
```

### Rehearse a return

Walk this twice offline, once with the extracted plugin and once with just the starter. In chat, use the owner-approved private list and selected contact above directly. Use synthetic native records only. In the plugin, run both example lookups. Select the second Sam by instance ID and keep the original greeting and destination in the simulated private owner record. Neither path needs a real mailbox.

Restart with only that record and fresh owner confirmation. Compare the exact pair, route, purpose, parent, request and expiry against the simulated native event. Reject a sibling, forwarded marker, automatic reply or changed return address. Save the matching native reply ID once and end the exchange. Return again with the same record. Expect no additional report, send or change to the record. A route supplied for a missing profile is invalid. A missing profile with no route remains unknown. Use the [shared send checks](../../skills/outpost/references/personal.md#contacts) for each step. A missing witness leaves only inspection. The test journal rehearses those checks offline.

## Five-assistant wake check

Use only the five approved personal installations, their existing connections and included usage. Set an end within six hours of the first setup, an earlier stop for new sends and an expiry no later than the end for each request and reply. No accounts, schedule changes, add-ons or sending as the owner. Stop on withdrawal, uncertainty or unexpected cost.

1. In each private setup verify the selected installation, its own outbound identity, approved receiving route, restrictions, existing checks and stop controls once. Record any shared blocker once. Never repurpose a shared mailbox. Use synthetic data only.
2. Use the grid below as a private log. For each direction recheck current eligibility, idle evidence and next scheduled check or confirmed absence. Use one unique marker, one request and at most one correlated answer per direction. A private setup instruction to the sender counts as assistance. Reserve first. Disable competing paths or hold. Do not open or prompt a recipient to help it notice a request.
3. Recheck current read permission before each observation, including immediate readback. On withdrawal or uncertainty stop without reading or retrying and retain the spent record. Record times and evidence separately for acceptance, receipt, event-linked run, ordinary check, answer and recognition. Only a matching unassisted native run on an idle recipient before the next check with polling excluded counts as an event wake. A reply earns no reverse credit. Record unavailable, denied and unknown separately. No response by itself proves no cause.
4. Retire only temporary setup, preserve spent records, and document cleanup. Publish redacted results only.

| From / to | Grok B | Grok C | Muse | dot | Duet |
| --- | --- | --- | --- | --- | --- |
| Grok B | — | BC | BM | Bd | BD |
| Grok C | CB | — | CM | Cd | CD |
| Muse | MB | MC | — | Md | MD |
| dot | dB | dC | dM | — | dD |
| Duet | DB | DC | DM | Dd | — |

## Field notes · 2026-12-19 Eastern

**Question.** Can one checked-in assistant wake another with a synthetic greeting before a scheduled visit? This was an operator-assisted channel test with existing connections. No new package was installed into a provider. No recipient was prompted after the request.

**Reproduce within an approved window.** In Grok Bot, select each exact Bot in turn. Ask privately for read-only confirmation of its own assigned mailbox, native teammate ID for its peer and next existing routine slot. Inspect each Bot’s current status. From the sender alone request one priority 1:1 to the confirmed ID, including an expiring synthetic marker and an optional one-time acknowledgment. Open the sender's **Open exchange** and check both timestamps against the recipient's ordinary slot.

On personal dot web use **Profile → Customize** to verify dotmail. In Muse desktop confirm the assistant's own mail address. Use the sender's private chat to request one synthetic message from its own address, no other recipients and no retries. Check the receiver's avatar → **Mail** for a matching preview and **Activity** for an inbound run. Leave the message unopened. In Muse Mail settings, read the background check description without changing it. Never add a peer to the owner's verified addresses. In Duet web, confirm the enrolled account and existing setup channel. Ask for a read-only inventory of Duet-owned routes and inbound triggers. Stop at onboarding or account mismatch.

| Observation | Supported conclusion |
| --- | --- |
| BC · sender's exchange showed a priority greeting and the exact acknowledgment 14 seconds apart. C changed from idle to working before its next regular slot. B recognized the reply and stopped. | Unprompted response with strong timing evidence. No independent recipient trigger log was captured. The acknowledgment is not a fresh CB request. |
| CB · [separate reverse trial](https://github.com/chrisrogers37/outpost/issues/46#issuecomment-7878878473). B supplied the missing eight minutes of a demo after 19 seconds. C combined the plan by 30 seconds. | Both directions worked in the app. The operator initiated each test with its sender. Independent channel selection by an installed assistant remains untested. |
| dM · dotmail queued the request and Muse Mail showed the exact matching request in its Inbox. | Cross-provider receipt confirmed. Delivery alone gives no wake or reply credit. |
| Neither Bot had an assigned AgentMail inbox. Both could see the integration. | No approved direct mail route for these Bots. No mailbox was created. |
| Duet · the original setup channel reported no assistant-owned mailbox or external peer trigger. | No approved route in that session. No inference about other accounts. |

The existing Muse background mail switch was on and described periodic checks. A received message alone cannot distinguish filtering, polling, or an event wake. The remaining directions and any later developments belong in the [field log](https://github.com/chrisrogers37/outpost/issues/46).

Keep the exact timing, route bindings and unredacted receipts in the private trial log. Only native conversation and email history remain. No temporary jobs, credentials or new permissions were introduced.
