# Following through on phone promises

**Product and demo brief | 28 December 2026 | Twilio Voice AI Hackathon, Track 1: The Voice AI Agent**

> "The email came. It says 'ride booked.' It doesn't say anything about a ramp."

That is the moment this product has to get right. A reminder to check the email has done its job. The company's promise is still open.

**Pitch:** Add the AI to an important phone call. Ask it to read back what each side needs to do. It calls you when you can check the result and gives you the exact details to take into the next conversation.

**Status:** Proposed product, not a list of shipped features. The [current spike](../README.md) tests the merged call without extracting or storing promises. [Real-call findings](./twilio-findings.md) are still pending. The [engineering guide](../AGENTS.md) turns this brief into build rules.

## 1. Who needs this and why

**Primary user:** Someone who handles a parent's services by phone, often from another city. They may speak to three representatives about one problem, have no written record of the important detail, and have little time to fix a mistake.

**User story:** As the person arranging my father's ride, I want to know whether the company assigned the vehicle he needs while there's still time to call back. If I reach a different representative, I don't want to reconstruct the conversation from memory.

| Tool | What it helps Asha do | What remains unresolved |
|---|---|---|
| Call summary | Remember that she discussed a ramp | Was a suitable vehicle actually assigned? |
| Calendar reminder | Remember to look for the email | Does the email contain what the company promised? |
| This agent | Check the specific outcome with Asha and retrieve the corrected reference | Asha still decides what to do and speaks for herself |

[Pixel Call Notes](https://support.google.com/phoneapp/answer/15257579?hl=en-nz) already offers summaries, next steps and reminder integration. Demonstrate the difference through the follow-up question and the second conversation. Don't claim to be the first.

## 2. The demo story: a ride to the wedding

**Fictional scenario.** Asha is getting married on Saturday. Her father uses a wheelchair. He has a ride booked, but the booking lists only a standard car. Asha calls the transport company on Thursday. She needs to know *which vehicle is coming*, not whether the booking exists.

### Thursday, 7 January: hear the promise while both people can correct it

Asha reaches a representative, asks permission to add the AI, calls the agent, opts into a callback and merges the calls. The agent waits for her command.

> **Asha:** "{{WAKE_PHRASE}}, introduce yourself."
>
> **Agent:** "Hello. I'm an AI that turns speech into notes about promises. I don't keep audio. If you'd like me to leave, just say so."

Only after the announcement finishes and required consent is in place does the agent capture commitments. It stays silent through the conversation.

> **Asha:** "The ride is for Saturday morning. How will I know it's the right van?"
>
> **Representative:** "We'll email you by noon tomorrow showing that a van with a ramp has been assigned. To keep the ride, reply yes by four tomorrow afternoon. Your reference is four seven two nine."
>
> **Asha:** "{{WAKE_PHRASE}}, what did you get?"
>
> **Agent:** "I heard you'll get an email showing a van with a ramp is assigned by noon Friday, the eighth of January. To keep the ride, reply yes by four that afternoon. Reference four seven two nine."
>
> **Representative:** "Sorry, the last two digits are nine two. It's four seven nine two."
>
> **Agent:** "Changed. The reference is four seven nine two."

The correction changes **one field on one promise**. The AI doesn't create a second ride, move the deadline or claim Asha promised to reply.

### Friday, 1 pm: the email arrived, but did it answer the question?

An hour after the promised time, the agent calls the opted-in number. It gives a generic introduction and checks that it has reached the intended person and that it is a good time before sharing details.

> **Agent:** "Does the email say a van with a ramp was assigned?"
>
> **Asha:** "The email came. It just says 'ride booked.'"
>
> **Agent:** "So the vehicle type is still missing. I heard the reply deadline was four this afternoon. Would you like the details for your call?"
>
> **Asha:** "Yes, slowly."
>
> **Agent:** "On Thursday, I heard you'd get an email by noon Friday showing a van with a ramp was assigned. The reference is four ... seven ... nine ... two."

**This is the minimum complete demo.** The agent records a partial outcome, not success. Asha has three hours before the reply deadline and the corrected reference in hand. The AI has not read her inbox, checked a dispatch system or inferred which vehicle is coming.

### Friday, 1:10 pm: carry the facts into a second call

**Signature feature, conditional on reverse-merge testing.** Asha asks the agent to wait, then adds the company to the callback herself. The agent stays silent through hold music, introduces itself again on command and waits for permission before sharing anything from Thursday.

> **New representative:** "I see the booking. What were you told?"
>
> **Asha:** "{{WAKE_PHRASE}}, read back Thursday's promise."
>
> **Agent:** "On Thursday, I heard an email would show a van with a ramp was assigned by noon Friday. Reference four seven nine two."
>
> **New representative:** "I can see the request, but no van was assigned. I'll send a revised email showing the ramp van by two today. The four o'clock reply deadline still applies."

Keep the original partial outcome. Link the new promise to it rather than rewriting the original deadline. If reverse merging isn't reliable, end the AI call after the private read-back. Asha repeats the facts herself; the agent cannot claim to have heard the second conversation.

### Friday, 3 pm: close only what Asha can verify

If the second promise was heard, Asha explicitly requested another check, and callback limits allow it:

> **Agent:** "Does the revised email say a van with a ramp was assigned?"
>
> **Asha:** "Yes, and I've replied yes."
>
> **Agent:** "Thanks. I've marked the revised email as received and your reply as sent."

Close the email commitment and the reported reply. **Don't mark the ride completed.** Getting the right email and getting to the wedding are different outcomes.

## 3. What the AI must understand

The unit of work is a specific outcome someone can check. Preserve the difference between a request, a promise, a condition and a completed action.

| Detail | Expected interpretation for the first call |
|---|---|
| Company action | Send an email showing that a van with a ramp has been assigned |
| Success test | Asha reports that the email explicitly identifies the ramp-equipped van |
| Company deadline | Friday, 8 January 2027, noon in the applicable local timezone |
| Customer requirement | Reply yes by 4 pm Friday to keep the ride; not a voluntary commitment unless Asha says so |
| Dependency | The email is expected before the reply; don't treat the reply as a prerequisite for sending the email |
| Context | Saturday morning ride; no invented pickup time, destination or company name |
| Reference | `4729` corrected to `4792`; only the corrected value is read back |
| Check time | Friday at 1 pm, subject to consent, local hours and limits |
| First outcome | Partial: email received, required detail missing |
| Second outcome | If captured separately, revised email verified by Asha; actual pickup unknown |

**Language matters.** Both voices arrive in one stream. Infer the responsible party only from explicit wording, never from assumed speaker identity. Ask if unclear. Say "I heard" for firsthand call notes and "you told me" for user reports. The notes are a reminder, not legal proof.

Test the same distinction outside transport:

| What was said | What the agent should check |
|---|---|
| "You'll receive fifty dollars by Friday." | Did the money arrive? |
| "We'll start processing the refund on Friday." | Did processing start? Don't promise a deposit. |
| "We'll refund you if you return the device." | Preserve the return condition. Ask for the missing due date. |
| "We can request a van with a ramp." | Capability or offer, not a promise to assign one |
| "It should arrive Friday." | Preserve uncertainty in the read-back |

## 4. Feature decisions

| Priority | Capability | Acceptance test |
|---|---|---|
| P0 | Merge, disclose and listen | No pre-announcement content enters extraction, storage or logs. Ordinary conversation produces no speech. |
| P0 | Wake phrase and keypad | Either participant can request a recap. Repeated partial prompts trigger it once. Press 1 to start, 2 to practise, 9 to leave. |
| P0 | Two-sided extraction | Preserve the company action, customer requirements, conditions, dates and reference without inventing details. |
| P0 | Read-back and correction | Speak for under 20 seconds, ask at most one missing detail, and reread only the corrected item. |
| P0 | Timed callback and outcome | With consent, call at a useful time, check the specific result and offer the facts if incomplete. |
| P0 | Objections, privacy and limits | An objection deletes the session's notes and ends only the AI leg. Opt-out cancels pending callbacks immediately. Enforce time, country, attempt and spend limits. |
| P0 | Solo practice | A first-time caller can complete the core loop unaided, including a real, explicitly authorised callback after 60 seconds. |
| Signature | Recall in the next merged call | After a fresh introduction and permission, read only the requested prior promise on the existing callback. Protect this before adding other extras. |
| P1 | Repeated missed dates | Use Twilio Conversation Memory for relevant history; corroborate each claim against stored outcomes before speaking. |
| P1 | Second language and read-only view | Only after the core flow passes. Authenticate access to private notes. |
| Later | Add a promise after the call, SMS or WhatsApp | Keep user reports distinct from witnessed facts. No messaging dependency for the demo. |

**Out of scope:** Booking rides, planning events, reading inboxes, recording calls, identifying speakers, general chat, calendars, native apps, advice, negotiation, automatic complaints or calling a company on the user's behalf.

## 5. Voice and callback rules

### During a call

- Wait for an explicit introduction command. A carrier merge itself is not a reliable start signal.
- In listening mode, respond only to the wake phrase, an objection or an explicit control. A keypress can stop a recap; background conversation should not.
- Accept a correction from either participant during the reply window. If several items could match, ask which one rather than guessing. Return to silence after 12 seconds without a reply.
- Ask for one missing detail in order: due date, reference, representative's first name. Don't repeat a declined question.
- If extraction is delayed, acknowledge briefly and use only grounded notes. If no promise was heard, say so. Never fill a gap to make the demo flow.

### When to check

| Situation | Proposed scheduling rule |
|---|---|
| Explicit time, such as noon | Check one hour later if still useful and permitted |
| Date only | Check the next morning at 10 am local time |
| Waiting until morning would miss a stated cutoff | Check progress that afternoon if permitted. Don't label an unexpired promise broken. |
| Customer action due soon | Mention it before the cutoff. If the normal check would be too late, ask about an earlier check. |
| Ambiguous date, timezone or conflicting deadlines | Clarify before scheduling. If no permitted window remains, explain the limitation rather than promise a call. |
| No answer | At most one retry, at least three hours later, only if useful and allowed. A 4 pm retry cannot help with a 4 pm cutoff. |

Use timezone-aware dates, store UTC and speak local dates in full. Restrict calls to 9 am to 8 pm local time. Consent, number and global caps, country restrictions and the callback kill switch override the schedule, including practice calls.

### How to respond

| Caller response | Agent action |
|---|---|
| "Yes, it happened." | Close only the outcome being checked. |
| "No." | Record the reported miss. Give the company if known, action, date and corrected reference; offer a slower repeat. |
| "Only part of it." | Record what arrived and keep the missing part open. |
| "I haven't checked" or "Not now." | Leave the result unknown. Ask when to call back; don't silently reschedule. |
| "They gave me another date." | Attribute it to the caller, preserve the earlier outcome and clarify the replacement date. |
| Wrong person, voicemail or fax | Disclose no details. Disable callbacks for a wrong number; use a generic voicemail or hang up on fax. |
| "Stop calling me." | Withdraw consent and cancel all pending jobs for that number. |
| "I don't want this AI on the call." | Stop capture, delete the session's notes and related pending work, say one sentence and leave. |

## 6. Solo practice for judges

The judge needs one phone and about two minutes. No account, dashboard or second participant.

1. Press **2**. The agent explains that this is a simulation and that it will play a fictional transport representative.
2. A different voice gives the ramp-van promise, noon deadline, reply condition and original reference. Use relative dates appropriate to the practice call.
3. Prompt the caller to say `{{WAKE_PHRASE}}`. Switch back to the witness voice and read the extracted notes.
4. Invite the caller to correct the reference to **4792**. Read back only the change.
5. Ask: "For this demo, may I call this number in one minute instead of waiting until tomorrow?" Only a clear yes schedules the callback. Explain if calling limits prevent it.
6. On the actual callback, ask about the ramp. The caller says, "The email just says ride booked." The agent recognises a partial result and retrieves **4792**.

Use the same extraction, validation, storage and callback paths as the live flow. Supply the fictional representative's lines directly to the extractor because the agent does not receive its own speech as caller input. Only the scripted setup and accelerated clock are simulated. Delete practice data within 24 hours.

## 7. How Twilio powers the experience

```mermaid
flowchart LR
    U[Caller] <-->|Carrier merge| C[Company]
    U <-->|Phone call| T[Twilio Programmable Voice]
    T <--> R[Conversation Relay]
    R <-->|WebSocket| S[FastAPI session]
    S -->|Wake or correction| A[Template read-back]
    A --> R
    S -->|After disclosure| E[Redaction and background AI extraction]
    E --> G[Grounding and date checks]
    G --> D[(PostgreSQL)]
    D -->|Latest verified fields| A
    D --> W[Follow-up worker]
    W -->|Consent and limits checked| T
    W -.->|Optional minimal history| M[Twilio Conversation Memory]
```

- **Conversation Relay:** Receive partial speech, final prompts and keypad events. Detect wake phrases and objections locally. Keep the LLM off the path to the first spoken response.
- **Extraction:** Use a strict schema and a short-lived, redacted buffer. Check supporting words, amounts, references and dates against the conversation. Don't persist evidence text. Resolve dates in code.
- **PostgreSQL:** Store structured promises, conditions, corrections, consent, outcomes and callback jobs. Claim jobs transactionally. Never blindly redial after a crash or duplicate status event.
- **Programmable Voice:** Call only the opted-in originating number. Use answering-machine detection and a detail-free opening. Never reveal old notes on an inbound call based on caller ID alone.
- **Conversation Memory:** Optional discovery of earlier patterns, not a dependency for retrieving the exact promise linked to a callback. Keep personal, accessibility and reference details out of shared history.

**Privacy boundary:** Store the service requirement only where needed for the check, not a diagnosis, family history or wedding details. Encrypt phone and reference fields. Don't log speech, names, phone numbers, references or tokens. Delete ordinary data 90 days after closure and support deletion on request.

**[LEGAL]** Disclosure is not a substitute for consent. Review live transcription, retention and automated-calling rules before public use. Until then, test only with consenting participants and fictional data, never real company staff.

## 8. Build plan and go/no-go decisions

**Feature freeze:** 17 January 2027. **Submission deadline:** 25 January 2027, 5 pm Pacific (26 January, 6:30 am IST). Work one milestone at a time.

| Dates | Build | Exit test |
|---|---|---|
| 27 to 30 Dec | Test adding the AI to an existing call and adding a company to an AI callback | Record both directions in [Twilio findings](./twilio-findings.md). Both voices reach the agent and both people hear it. |
| 31 Dec to 4 Jan | Licence visibility, hosting basics, CI, state machine, introduction, silence, objection | Replays pass and a real merged call works. |
| 5 to 9 Jan | Two-sided extraction, grounding, date rules, recap and corrections | At least 15 of 20 scripted calls fully correct. This is an interim gate, not the final target. |
| 10 to 13 Jan | Consent, scheduling, outcomes, retry, voicemail and opt-out | A real callback recognises the incomplete email and reads the corrected reference. |
| 14 to 17 Jan | Solo practice, deployment and spending limits first | A new tester completes practice unaided. Start second-call recall only if these pass by 15 Jan and reverse merging works. |
| 17 Jan | Freeze features | All P0 tests pass. Cut unproven extras. |
| 18 to 22 Jan | Call fixes, measurements, README, architecture diagram and video | Publish results including misses; video under three minutes. |
| 23 to 24 Jan | Submit early, tag the release and disable automatic deployment | Verify the submitted links and live number from a new phone. |

### Test the riskiest assumption first

Use two phones and a consenting friend. Repeat across two carriers and, if possible, both iPhone and Android. Check echo, overlapping speech, both voices triggering the wake phrase, keypad delivery, signature validation, announcement playback and whether the agent can leave without ending the human call. [Carrier support varies](https://support.apple.com/en-us/111787).

| Observed result | Decision |
|---|---|
| Both merge directions work | Build the core loop and protect the second-call demonstration. |
| Only adding the AI works | Give Asha the facts privately. Do not present a second merged call as supported. |
| Adding the AI fails, either voice is missing, or either person cannot hear it | Stop. The owner chooses between a Twilio-hosted conference and a post-call reporting flow. The latter loses live correction and must say "you told me". |

## 9. Evidence to collect

This week, interview three people who manage services for someone else. Ask about the last promise that fell through, how they found out, what they had to repeat and when they could still have acted. By 14 January, let them try the flow without coaching. Quote only with permission.

| Metric | Target, not a result | Measurement |
|---|---|---|
| Correct commitments | At least 90% | Score 20 scripted calls against expected actions, parties, conditions, amounts and dates. Include calls with no promise. |
| Invented details | 0 | Compare every spoken fact with the script or an explicit user report. |
| Unwanted speech | 0 | Count unsolicited responses during ordinary listening in replays and live tests. |
| Wake detection | At least 95% | 40 attempts across two carriers, both voices and overlapping speech |
| Wake to first text / audible speech | Median under 300 ms / 1.5 s | Metadata timings / separately consented external test recordings |
| Correct single-item edits | At least 95% | Verify the intended field changes once and unrelated fields remain intact. |
| Duplicate callbacks | 0 | Exercise two workers, repeated events and a crash during dialling. |
| Objection handling | 100% | Verify deletion and exit during announcement, listening and recap. |
| Unaided practice completion | At least 90% | Count first-time testers who finish through callback without help. |

Publish sample sizes, failures and limitations in the [README](../README.md). Include the misleading success case ("email received, ramp missing"), ambiguous dates, partial fulfilment, spoken references, crosstalk, transfers, objections and attempts to make the agent ignore its instructions.

## 10. Presentation and submission

**Opening line:** "Asha's dad has a ride to her wedding. The booking is real. The van with a ramp is still just a promise."

| Video time | What judges see and hear |
|---|---|
| 0:00 to 0:10 | "The email came." Cut to the agent asking whether it specifies a ramp. |
| 0:10 to 0:25 | Establish Saturday's wedding and Friday's 4 pm reply deadline. |
| 0:25 to 0:55 | Show a real merge, disclosure and silence while the representative speaks. |
| 0:55 to 1:20 | Read back the two parts and correct 4729 to 4792 live. |
| 1:20 to 1:45 | Label the time jump. Show the actual outbound call and the incomplete email outcome. |
| 1:45 to 2:15 | Show recall with a new representative if tested. Otherwise show Asha using the private read-back herself. |
| 2:15 to 2:30 | Show what was resolved and what remains unknown. Don't imply the AI arranged the ride. |
| 2:30 to 2:45 | Show the architecture and measured results, including one limitation. |
| 2:45 to 2:55 | Show the live number and "Press 2 to practise." |

Use a consenting friend, fictional details and original visuals. A simple timeline can show the noon promise, 1 pm check and 4 pm cutoff. If time remains, reuse it on a landing page with the practice instructions. No private records or dashboard are needed.

- [ ] Owner chooses the project name and wake phrase by the end of the merge test.
- [ ] Recheck the [official rules](https://twilio.devpost.com/rules) and [FAQ](https://twilio.devpost.com/details/faqs), including credit availability. Request the $25 credit after 4 January and before 22 January if eligible.
- [ ] Submit the track, written description, public repository with visible open-source licence, setup, architecture, measured results, privacy limits and solo/two-person test instructions.
- [ ] Publish a public YouTube video under three minutes in English or with English subtitles. Show real calls and clearly label simulation and time compression.
- [ ] Complete the consent review before opening access. Keep the number live and free through 16 February 2027. Monitor spend and availability; observe the post-deadline change freeze until winners are announced.

## Engineering guide

These decisions were carried into [AGENTS.md](../AGENTS.md) on 28 December 2026. That file describes the target, not the current implementation. Still open: the reverse-merge test, the longer callback limit and `[VERIFY]` whether interruption can switch to keypad-only during a call.
