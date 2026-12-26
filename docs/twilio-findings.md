# Twilio findings

Observed Twilio behaviour, recorded from real calls. Where it differs from AGENTS.md, trust what is recorded here and correct AGENTS.md (engineering rule 9).

Record only what was actually observed. Leave a cell blank rather than guess.

## Milestone 0: merged-call go/no-go

### Test calls

| # | Date | Owner phone, OS, carrier | Other phone, OS, carrier | Speech setup (A/B/C) | Notes |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |

### Checklist

| Check | Result (pass / fail / not tried) | Evidence (log events, what was heard) |
|---|---|---|
| The merge works on the owner's phone and plan | | |
| Both voices are transcribed (`prompt` events while each person speaks) | | |
| Both people hear the agent | | |
| The agent does not transcribe itself, or echo filtering handles it (`echo_suspected`) | | |
| The wake phrase works from both voices | | |
| The wake phrase works while the other person is talking | | |
| Keypresses arrive after merging (`dtmf` events) | | |
| The agent can leave without ending the other two people's call | | |
| WebSocket signature validation passes (`signature_check` with `path=/twilio/relay`) | | |

### `[VERIFY]` items from AGENTS.md section 7

| Item | Finding |
|---|---|
| Twilio signs the exact `wss://` URL from the TwiML | |
| `partialPrompts` sends `last: false` messages with setup A (Deepgram default model) | |
| Shape of `info` events for speaker events and tokens played (`info` log: `info_name`, `keys`) | |
| Whether Twilio finishes queued speech before acting on `end` | |
| Fields sent to the `connect-action` callback (`SessionStatus`, `SessionDuration`?) | |
| Wake-to-first-text latency (`wake` log, `latency_ms`) | |

### Wake phrase mishearings

Add these to `WAKE_ALIASES`.

| Heard as | Times |
|---|---|
| | |
