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

### Test calls: three numbers, a conference and Gemini voices

Unverified until tried on real calls. Record what happens here.

| Item | Finding |
|---|---|
| Twilio signs the Media Streams WebSocket handshake (`X-Twilio-Signature`) as it does Conversation Relay's. If not, `/twilio/sim/stream` refuses every stream | |
| A conference participant dialled from our number to another of our numbers reaches that number's "a call comes in" webhook, with `From` set to the number we dialled from | |
| The witness on Conversation Relay hears both other conference lines, and they hear it | |
| Gemini Live accepts 8 kHz telephony audio (`audio/pcm;rate=8000`) with acceptable recognition, or 16 kHz is needed | |
| Gemini voices stay quiet while the witness speaks, given proactive audio is on for `gemini-live-1` | |
| Delay from someone finishing speaking to the Gemini voice starting (Twilio to Gemini and back) | |
| A follow-up to a browser (`client:u_...`) rings a registered Twilio Voice SDK device and reaches `/twilio/voice/followup` with no `AnsweredBy` | |
| The browser's muted listening leg hears the whole conference | |

### The witness on Gemini Live (`WITNESS_VOICE_ENGINE=gemini`)

Unverified until tried on real calls. The design: Media Streams to `/twilio/witness/stream`, one Gemini session that only transcribes, and one that only reads template lines aloud. Record what happens here.

| Item | Finding |
|---|---|
| `GEMINI_WITNESS_VOICE` (default `Fola`) exists for the chosen model (`client.voices.list`) | |
| The reading voice says each line word for word. Count `witness_voice_drifted` logs, which cut a line off | |
| The listening session never sends audio we would need, and its transcripts arrive as partials early enough for the wake phrase | |
| Gemini transcribes both merged voices, and does not transcribe the witness itself (no echo filter on this path) | |
| A Twilio `mark` comes back when each line finishes playing, so "announced" is recorded at the right moment | |
| Wake to audible speech, against the 1.5 second target in AGENTS.md section 11 | |
| A dropped WebSocket ends the call: Media Streams has no `applicationReconnect`, unlike Conversation Relay | |
| On a follow-up, only a keypress can interrupt the witness; speech cannot | |

### Wake phrase mishearings

Add these to `WAKE_ALIASES`.

| Heard as | Times |
|---|---|
| | |
