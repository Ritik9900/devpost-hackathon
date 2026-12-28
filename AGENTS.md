# AGENTS.md: {{PROJECT_NAME}}

Reference for AI coding agents and humans building this repo. Read sections 1 to 4 before writing code, then the section for your task.

- **Written:** 26 December 2026. Twilio facts were checked that day against the Twilio docs and `twilio` Python SDK 9.14.1.
- **Updated:** 28 December 2026 to follow [docs/refined-idea.md](./docs/refined-idea.md), the product and demo brief.
- **Labels:** `[VERIFY]` means unconfirmed. Test it before relying on it. `[LEGAL]` means a qualified person must review it.
- **Placeholders:** `{{PROJECT_NAME}}`, `{{WAKE_PHRASE}}` and `{{TWILIO_NUMBER}}` are chosen by the human owner. The hackathon FAQ says not to use AI to name the project, so agents must never suggest or fill in a name.

---

## 1. What we are building

**One line:** an AI witness you merge into an important phone call. It reads back what each side needs to do, calls you when you can check the result, and gives you the exact details for the next conversation.

**Who it is for:** people who handle a parent's services by phone, often from another city.

**The story (fictional): a ride to the wedding**

Asha is getting married on Saturday. Her father uses a wheelchair, and his booked ride lists only a standard car.

1. On Thursday, 7 January, Asha calls the transport company, asks to add the AI, dials our number, opts into a callback and merges the calls.
2. She says "{{WAKE_PHRASE}}, introduce yourself". The agent says it is an AI noting promises, then goes quiet.
3. The rep says: "We'll email you by noon tomorrow showing that a van with a ramp has been assigned. To keep the ride, reply yes by four tomorrow afternoon. Your reference is four seven two nine."
4. Asha says "{{WAKE_PHRASE}}, what did you get?" The agent reads back the company's action, what Asha must do, both deadlines and the reference.
5. The rep corrects the reference to four seven nine two. The agent changes that one field.
6. On Friday at 1 pm the agent phones Asha: "Does the email say a van with a ramp was assigned?"
7. The email says only "ride booked". The agent records a **partial** outcome and gives her the corrected facts, three hours before the reply deadline.
8. If reverse merging works, she adds the company to the callback, and the agent reads back Thursday's promise to a new rep.

**What makes it different:** it checks the specific outcome, not just the reminder, and follows the promise into the next conversation. Do not dilute this into a general note taker or assistant. Others already offer call summaries, so never claim to be first.

### Hackathon constraints that affect the build

| Constraint | Effect on us |
|---|---|
| Deadline 25 January 2027, 5:00 pm Pacific (6:30 am IST, 26 January) | Feature freeze on 17 January |
| Must use Conversation Relay, Agent Connect, Media Streams or Elastic SIP Trunking | We use Conversation Relay |
| Five equally weighted criteria: technology, design, impact, innovation, presentation | Polish one flow; add no side features |
| Judges may never call, and may judge from video, text and repo | README, metrics and video are deliverables |
| Judges who do call will be alone | Practice mode (F8) is required |
| Public repo with a visible open-source licence | Add `LICENSE` in the first commit; never commit secrets |
| Must stay live and free until 16 February 2027 | Always-on hosting, spend caps, monitoring |
| No changes to repo or app after the deadline until winners are announced | Tag the release; disable auto-deploy |
| Original work, solely owned by the entrant | Never copy employer or client code |

---

## 2. Rules for coding agents

### Product rules (never break these)

1. **Silent by default.** In `LISTENING`, send no speech unless the wake phrase was heard or someone objected.
2. **Announce first.** Extract and store nothing said before the announcement has finished playing.
3. **Leave when asked.** If anyone objects, say one sentence, delete the session's notes and related pending work, and end our leg.
4. **Say "I heard", never "confirmed" or "agreed".** Both voices arrive as one audio stream, so we cannot prove who spoke. Say "you told me" for anything the user reports later. Take the responsible party only from explicit wording, and ask if unclear.
5. **Never invent.** Every amount, date and reference must appear in the transcript or in an explicit user report. If one is missing, ask or say it was not given.
6. **Never act as the user.** No negotiating, no advice, no agreeing to anything, no pretending to be human. A customer requirement is not a task the user accepted unless they say so.
7. **Store promises, not transcripts or audio.** Transcript text stays in memory and is dropped when the session ends.
8. **Only call people who opted in**, at the number they called from, within allowed hours and limits.

### Engineering rules

1. Do one milestone at a time (section 13). Do not start the next until its exit test passes.
2. Do not add features outside section 3. Propose them in `docs/ideas.md`.
3. Domain code must not import Twilio, FastAPI, SQLAlchemy or an LLM SDK.
4. No LLM call sits between the wake phrase and the first spoken word. Recaps come from templates.
5. All times are timezone-aware and stored in UTC. All money is integer minor units plus a currency code.
6. Validate the Twilio signature on every webhook and on the WebSocket handshake.
7. Never log phone numbers, transcript text, names, reference numbers or tokens.
8. New behaviour needs a test. A bug found on a real call needs a replay fixture (section 11).
9. If Twilio behaves differently from this file, trust the observed behaviour, record it in `docs/twilio-findings.md` and correct this file.
10. Never place a real phone call, buy a number or change the Twilio Console without the owner's approval.

### Commands

Run Python commands from `backend/`. Open `frontend/index.html` directly for the standalone, simulated walkthrough.

```bash
uv sync                                             # install
docker compose up -d db                             # local Postgres
uv run alembic upgrade head                         # migrate
uv run python run.py --reload                       # API on 127.0.0.1:8080
uv run python -m http.server 5500 --bind 127.0.0.1 --directory ../frontend
uv run python -m app.worker                         # follow-up worker
uv run pytest                                       # unit, integration, replay
uv run python -m evals.run                          # 20 scripted calls
uv run ruff check . && uv run ruff format --check . && uv run ty check
```

---

## 3. Features

**P0** must ship. **Signature** is the headline extra: it depends on the reverse-merge test, and is protected before any other extra. **P1** only after every P0 exit test passes. **Later** and **P2** are after the hackathon.

| ID | Feature | Priority | Done when |
|---|---|---|---|
| F1 | Merge in and wait | P0 | A caller hears a short greeting and can merge without the agent talking over the company |
| F2 | Announce and listen | P0 | The announcement plays once on command, and nothing said earlier is extracted, stored or logged |
| F3 | Wake phrase and keypad | P0 | Works from either voice, including mid-sentence; repeated partials trigger once; 1 starts, 2 practises, 9 leaves |
| F4 | Two-sided extraction and recap | P0 | Keeps the company action, customer requirements, conditions, dates and reference; under 20 seconds of speech; asks for at most one missing detail |
| F5 | Corrections | P0 | A corrected reference changes that one field and only the change is re-read |
| F6 | Objection and leave | P0 | Any objection triggers one sentence, deletion and exit of the AI leg only |
| F7 | Follow-up call and outcome | P0 | Calls at a useful time, checks the specific result (including partial) and offers the facts if incomplete |
| F8 | Practice mode | P0 | A first-time caller completes the loop alone, with a real, authorised callback after 60 seconds |
| F9 | Opt-in, opt-out, limits | P0 | No callback without recorded consent; "stop calling me" cancels at once; time, country, attempt and spend limits hold |
| F15 | Recall in the next merged call | Signature | After a fresh introduction and permission, reads only the requested prior promise |
| F10 | Repeated missed dates (Conversation Memory) | P1 | Mentions an earlier pattern only when stored outcomes corroborate it |
| F11 | Second language for the user | P1 | Follow-up calls run in the user's chosen language |
| F12 | "What am I waiting on?" | P1 | The agent rings the caller back before reading details, because caller ID can be faked |
| F13 | Web page of open promises | P1 | Read-only page behind a one-time code |
| F14 | SMS summary | P2 | US SMS needs sender registration, so do not depend on it for the demo |
| F16 | Add a promise after the call, SMS or WhatsApp | Later | User reports stay distinct from witnessed facts |

**Out of scope:** booking rides, planning events, reading inboxes, speaker identification, call recording, placing calls to a company for the user, general chat, calendars, legal or financial advice, negotiation, automatic complaints, mobile apps.

---

## 4. Conversation design

### 4.1 States

```mermaid
stateDiagram-v2
    [*] --> GREETING
    GREETING --> CONSENT: first-time caller
    GREETING --> WAITING_FOR_MERGE: known caller
    CONSENT --> WAITING_FOR_MERGE
    GREETING --> PRACTICE: presses 2
    WAITING_FOR_MERGE --> ANNOUNCING: "introduce yourself" or presses 1
    ANNOUNCING --> LISTENING: announcement finished playing
    LISTENING --> RECAPPING: wake phrase
    RECAPPING --> AWAITING_REPLY: recap finished
    AWAITING_REPLY --> RECAPPING: correction
    AWAITING_REPLY --> LISTENING: answered, or 12 seconds pass
    ANNOUNCING --> LEAVING: objection
    LISTENING --> LEAVING: objection or "leave"
    RECAPPING --> LEAVING: objection
    AWAITING_REPLY --> LEAVING: objection or "leave"
    PRACTICE --> LISTENING: practice rep's lines finished
    LEAVING --> [*]
```

Any state goes to `ENDED` when the caller hangs up or the session limit is reached.

| State | May speak? | May extract? | Notes |
|---|---|---|---|
| `GREETING`, `CONSENT` | Yes | No | The company is on hold, so keep it under 8 seconds |
| `WAITING_FOR_MERGE` | One reminder after 45 s | No | Check speech only for the start command, then discard it |
| `ANNOUNCING` | Yes | No | Listen for objections while speaking |
| `LISTENING` | **No** | Yes | Exceptions: wake phrase, objection |
| `RECAPPING` | Yes | Yes | A keypress stops it; speech does not |
| `AWAITING_REPLY` | Only to respond | Yes | Accepts a yes, a correction or a missing detail without the wake phrase |
| `LEAVING` | One sentence | No | Then send `end` |

**Why an explicit start command?** We only see one inbound call from the user. Nothing tells us when they tap "merge", so an automatic announcement would usually play before the company can hear it.

### 4.2 Scripts

Keep these in `app/domain/scripts.py`. Write numbers and dates as words for speech.

| Moment | Words |
|---|---|
| Greeting, known caller | "I'm ready. Merge me in, then say {{WAKE_PHRASE}}, introduce yourself. Or press two to practise." |
| Greeting, new caller | "Hi, I'm an AI that notes what companies promise you. May I call this number back when a promise is due? Yes or no." |
| Announcement | "Hello. I'm an AI that turns speech into notes about promises. I don't keep audio. If you'd like me to leave, just say so." |
| Recap | "I heard {what}, by {due}. {requirement} Reference {reference}. {question}" |
| Nothing found | "I haven't heard a specific promise yet." |
| Correction | "Changed. The {field} is {value}." |
| Objection | "Of course. I'm leaving now, and my notes are deleted." |
| Follow-up opening | "Hi, it's your AI call witness. Am I speaking with the person who asked me to check on something? Is now a good time?" |
| Follow-up question | "Does {what you received} say {expected detail}?" |
| Partial outcome | "So {missing detail} is still missing. {cutoff} Would you like the details for your call?" |
| Chase facts | "On {call_day}, I heard {what} by {due}. The reference is {reference}." Read slowly; offer to repeat. |
| Voicemail | "Hi, your call witness has a reminder for you. Call this number when you're free." |

Follow-up wording depends on the promise: ask about the observable result ("Did the money arrive?", "Did processing start?"). Voicemail and the opening must never include the company, amount or reference number. The spike's `scripts.py` still has the earlier announcement; align it in milestone 1.

### 4.3 Wake phrase

- The owner picks it: two or three words, distinctive sounds, not a common name, not a trademark.
- Test it on real merged calls before fixing it. Add phrases that get misheard to `WAKE_ALIASES`.
- Pass it in Conversation Relay `hints`.
- The wake phrase alone means "recap".

| After the wake phrase | Command |
|---|---|
| "introduce yourself", "say hello" | `START` |
| nothing, "recap", "what did you get", "read that back" | `RECAP` |
| "wait", "hold on" (on a callback) | `WAIT` |
| "read back Thursday's promise" (on a callback) | `READ_PRIOR` |
| "add ...", "note that ..." | `ADD` |
| "that's wrong", "change ..." | `CORRECT` |
| "leave", "goodbye", "hang up" | `LEAVE` |

Match commands with keyword rules. If nothing matches, treat it as `RECAP`.

### 4.4 Missing details

Ask for at most one per recap, in this order: due date, reference number, rep's first name. Do not ask twice for something they declined to give.

Either participant may correct a recap during the 12-second reply window. If several items could match, ask which one.

### 4.5 Second call on a callback (F15)

Only if reverse merging passes milestone 0.

1. The user asks the agent to wait, then adds the company herself.
2. The agent stays silent through hold music and menus, with no 45-second reminder and no extraction.
3. On command it introduces itself again. Any earlier disclosure does not carry over.
4. It reads only the promise the user asks for, after permission.
5. A new promise is linked to the old one. Never rewrite the original deadline or outcome.

If reverse merging is unreliable, end the call after the private read-back. The user repeats the facts herself, and the agent must not claim to have heard that conversation.

---

## 5. Architecture

```mermaid
flowchart LR
    U[User's phone] --- C[Company]
    U -->|merged leg| T[Twilio number]
    T -->|TwiML webhook| API[FastAPI app]
    T <-->|Conversation Relay WebSocket| API
    API --> SM[Session state machine]
    SM --> EX[Promise extractor]
    EX --> LLM[LLM provider]
    API --> DB[(Postgres)]
    W[Follow-up worker] --> DB
    W -->|Calls API| T2[Twilio outbound call]
    T2 --> U
    API --> M[Twilio Conversation Memory]
    W --> M
```

**Two processes, one codebase**

- `api`: webhooks and live WebSocket sessions.
- `worker`: finds due follow-ups, places calls, syncs promises to Conversation Memory and runs clean-up.

### Decisions

| # | Decision | Reason |
|---|---|---|
| 1 | Python 3.12+, FastAPI, async | The API is I/O bound, and Twilio's Gemini and Python samples use it |
| 2 | Conversation Relay directly, not Agent Connect | We need exact control of silence. Agent Connect is built around replying to each message. Both are recommended options for the hackathon |
| 3 | Postgres is the source of truth | Due dates and callback state must be exact and transactional |
| 4 | Conversation Memory holds a minimal copy of finished promises (P1) | It powers "this has happened before". Its writes are asynchronous, so never use it for state or to retrieve the promise linked to a callback |
| 5 | Follow-up jobs live in Postgres, claimed with `FOR UPDATE SKIP LOCKED` | Survives restarts without adding a queue service |
| 6 | Extraction runs in the background during the call | The recap can start immediately when asked |
| 7 | Recaps use templates, not free LLM text | Predictable, fast and testable |
| 8 | No Conversation Intelligence, no `conversationConfiguration` | Both would keep conversation content, which breaks product rule 7 |

### Repo structure

Shared files and the standalone frontend are at the repository root. Python paths in this guide are relative to `backend/`.

```text
.
├── AGENTS.md                     # this file
├── README.md                     # for judges: what, demo, architecture, setup, metrics
├── LICENSE
├── .gitignore
├── .github/workflows/ci.yml
├── docs/{refined-idea,architecture,twilio-findings,privacy,runbook,ideas}.md
├── frontend/                     # static landing page and interactive demo
└── backend/                      # Python project, detailed below

backend/
├── pyproject.toml, uv.lock
├── Dockerfile, docker-compose.yml
├── .env.example
├── alembic/                      # database migrations
├── app/
│   ├── main.py                   # create_app(): wiring only
│   ├── worker.py                 # worker entry point
│   ├── config.py                 # pydantic-settings; fail fast on missing values
│   ├── api/
│   │   ├── voice_inbound.py      # inbound TwiML
│   │   ├── voice_followup.py     # follow-up TwiML after answering-machine detection
│   │   ├── voice_status.py       # call status and <Connect> action callbacks
│   │   ├── relay_ws.py           # Conversation Relay WebSocket
│   │   └── health.py
│   ├── domain/                   # pure Python, no I/O
│   │   ├── session.py            # state machine: (state, event) -> (state, effects)
│   │   ├── followup.py           # follow-up call state machine
│   │   ├── promise.py            # Promise model, validation, missing details
│   │   ├── commands.py           # wake phrase and command parsing
│   │   ├── objection.py
│   │   ├── due_dates.py          # "by Friday" -> timezone-aware datetime
│   │   ├── redact.py
│   │   └── scripts.py            # every spoken line
│   ├── services/
│   │   ├── call_session.py       # runs effects from the state machine
│   │   ├── extraction.py         # rolling buffer, debounce, grounding check
│   │   ├── followups.py          # scheduling, retries, quiet hours
│   │   └── consent.py
│   ├── integrations/
│   │   ├── twilio/
│   │   │   ├── security.py       # signature checks
│   │   │   ├── twiml.py          # TwiML builders
│   │   │   ├── relay_messages.py # typed inbound and outbound messages
│   │   │   ├── calls.py          # outbound calls
│   │   │   └── memory.py         # Conversation Memory
│   │   └── llm/
│   │       ├── base.py           # Extractor protocol
│   │       └── <provider>.py
│   ├── db/                       # engine, models, repositories
│   └── observability/            # JSON logs, metrics
├── prompts/extract_promises.md
├── evals/                        # 20 scripted calls and the runner
├── scripts/setup_twilio.py       # idempotent setup, prints a plan first
└── tests/{unit,integration,replay}/
```

---

## 6. Twilio setup

The owner does these steps in the Console.

1. **Upgrade the account.** Trial accounts do not include Conversation Relay. Hackathon credit is $25 per entrant, requested before 22 January, and none is issued from 23 December to 4 January. To start testing sooner, upgrade with your own money.
2. **Accept the AI terms.** Go to Voice settings, then Privacy & Security, and accept the *Predictive and Generative AI/ML Features Addendum*. Conversation Relay will not work without it.
3. **Buy a voice number.** Use a US local number, because judges are likely to call from the US. The FAQ says the first month is free for US and Canadian numbers.
4. **Point the number at the app.** "A call comes in": `POST https://<PUBLIC_HOST>/twilio/voice/inbound`. Status callback: `POST https://<PUBLIC_HOST>/twilio/voice/status`.
5. **Create an API key** for REST calls. The Auth Token is still needed to check signatures.
6. **Set Voice Geographic Permissions** to only the countries we call: the US, Canada and the owner's own country. This limits toll fraud.
7. **Set usage triggers** for daily spend, for example at $3 and $8.
8. **Create a Memory Store** (section 7.6).

**Published US prices, to check before launch:** Conversation Relay $0.07 per minute, inbound local $0.0085 per minute, outbound from $0.014 per minute, answering-machine detection $0.0075 per call. A merged-call minute costs about $0.08 before LLM costs, so $25 covers roughly 300 minutes. Calls to other countries cost more.

---

## 7. Twilio integration

### 7.1 Endpoints

| Endpoint | Called by | Returns |
|---|---|---|
| `POST /twilio/voice/inbound` | Incoming call | TwiML with `<Connect><ConversationRelay>` |
| `POST /twilio/voice/followup?job={id}` | Outbound follow-up is answered | Conversation Relay for a person, `<Say>` for voicemail |
| `POST /twilio/voice/connect-action` | Conversation Relay session ends | `<Hangup/>` |
| `POST /twilio/voice/status` | Call status changes | `204` |
| `WSS /twilio/relay` | Conversation Relay | JSON messages |
| `GET /healthz`, `GET /readyz` | Hosting platform | `200` |

Webhooks must respond quickly. Do no LLM or Memory work in them.

### 7.2 Signature checks

Twilio signs webhooks and the WebSocket handshake with `X-Twilio-Signature`.

- Check against the **public** URL Twilio called, not the internal URL behind the proxy.
- Tested with SDK 9.14.1: `wss://h/ws` does not validate against a signature for `wss://h/ws/`. Use no trailing slash anywhere.
- `[VERIFY]` that Twilio signs the exact `wss://` string from the TwiML. Log pass or fail (never the signature) in milestone 0.
- Also pass a random single-use session token as a `<Parameter>` and check it in the `setup` message.

```python
# app/integrations/twilio/security.py
from fastapi import HTTPException, Request, WebSocket
from twilio.request_validator import RequestValidator


class TwilioSignature:
    def __init__(self, auth_token: str, public_host: str) -> None:
        self._validator = RequestValidator(auth_token)
        self._host = public_host

    async def check_webhook(self, request: Request) -> dict[str, str]:
        form = {k: str(v) for k, v in (await request.form()).items()}
        query = f"?{request.url.query}" if request.url.query else ""
        url = f"https://{self._host}{request.url.path}{query}"
        signature = request.headers.get("X-Twilio-Signature", "")
        if not self._validator.validate(url, form, signature):
            raise HTTPException(status_code=403)
        return form

    def websocket_is_valid(self, ws: WebSocket) -> bool:
        url = f"wss://{self._host}{ws.url.path}"
        signature = ws.headers.get("X-Twilio-Signature", "")
        return self._validator.validate(url, {}, signature)
```

`request.form()` needs the `python-multipart` package.

### 7.3 TwiML for the merged call

```python
# app/integrations/twilio/twiml.py
from twilio.twiml.voice_response import Connect, VoiceResponse


def merged_call_twiml(
    *, host: str, session_id: str, token: str, greeting: str, hints: str, voice: str | None = None
) -> str:
    response = VoiceResponse()
    connect = Connect(action=f"https://{host}/twilio/voice/connect-action", method="POST")
    options = {"voice": voice} if voice else {}
    relay = connect.conversation_relay(
        url=f"wss://{host}/twilio/relay",
        welcome_greeting=greeting,
        welcome_greeting_interruptible="any",
        language="en-US",
        tts_provider="ElevenLabs",
        transcription_provider="Deepgram",
        hints=hints,
        interruptible="dtmf",
        report_input_during_agent_speech="any",
        dtmf_detection=True,
        partial_prompts=True,
        echo_prompt_filtering=True,
        application_reconnect=True,
        events="speaker-events tokens-played",
        **options,
    )
    relay.parameter(name="session_id", value=session_id)
    relay.parameter(name="token", value=token)
    response.append(connect)
    return str(response)
```

| Setting | Why |
|---|---|
| `interruptible="dtmf"` | Two people talking would constantly cut off the recap. A keypress still stops it |
| `reportInputDuringAgentSpeech="any"` | The default is `none`. We must hear objections and corrections while speaking |
| `echoPromptFiltering="true"` | Merged calls can echo the agent's voice. Twilio recommends ElevenLabs with this |
| `partialPrompts="true"` | Two people talking can delay the end of a turn, so the wake phrase must be caught early |
| `applicationReconnect="true"` | Keeps the call alive if our WebSocket drops |
| `events` | Tells us when the announcement has finished playing |
| No `intelligenceService` | Conversation Relay transcripts are not stored by Twilio by default. Keep it that way |

**SDK naming trap:** in SDK 9.14.1 most arguments are snake_case, but `speechTimeout`, `ignoreBackchannel` and `deepgramSmartFormat` are camelCase.

**Speech settings to compare in milestone 0**

| Setup | Settings |
|---|---|
| A (start here) | Deepgram default model with `partialPrompts` |
| B | A plus `turn_detection=True` |
| C | `speech_model="flux"` with `partialPrompts` |

`[VERIFY]` One Twilio page says `partialPrompts` works only with Deepgram Flux, while the main reference does not say so. If A sends no `last: false` messages, use C.

### 7.4 WebSocket messages

**From Twilio**

| `type` | Key fields | What we do |
|---|---|---|
| `setup` | `sessionId`, `callSid`, `from`, `direction`, `customParameters`; with reconnect also `connectionType`, `reconnectAttempt` | Check the token, then load or restore the session |
| `prompt` | `voicePrompt`, `lang`, `last` | `last: false`: look only for the wake phrase and objections. `last: true`: also add to the buffer |
| `dtmf` | `digit` | `1` start, `2` practise, `9` leave |
| `interrupt` | `utteranceUntilInterrupt`, `durationUntilInterruptMs` | Stop the current recap |
| `info` | `name`, `value` | Detect when our speech ends |
| `error` | `description` | Log the code and count it |

**To Twilio**

```json
{"type": "text", "token": "I heard you'll get an email by noon Friday.", "last": true}
{"type": "config", "language": {"code": "en-US", "voice": "<voice id>"}}
{"type": "end", "handoffData": "{\"reason\":\"objection\"}"}
```

- Do not set `interruptible` on `text` messages. It is a boolean that overrides the session's `dtmf` setting.
- Ten malformed messages in a row close the connection.
- To hang up, send `end`. Closing the WebSocket triggers a reconnect instead.
- Changes to `voice` apply to the next text we send. Rate limits apply, so never send `config` in a loop.
- The same partial text can arrive many times. Act on a wake phrase **once per turn**.
- `[VERIFY]` the exact `info` payloads for speaking and played-token events. If they are unreliable, estimate speech time at 2.5 words per second plus one second.
- Conversation Relay sends nothing while callers are silent, so run our own timers.

```python
# app/api/relay_ws.py (shape of the handler)
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/twilio/relay")
async def relay(ws: WebSocket) -> None:
    services = ws.app.state.services
    if not services.signature.websocket_is_valid(ws):
        await ws.close(code=1008)
        return
    await ws.accept()

    setup = json.loads(await ws.receive_text())
    session = await services.sessions.open_or_resume(setup)
    if session is None:  # wrong type, or bad or reused token
        await ws.send_text(json.dumps({"type": "end"}))
        return

    try:
        async for raw in ws.iter_text():
            for message in await session.handle(json.loads(raw)):
                await ws.send_text(json.dumps(message))
    except WebSocketDisconnect:
        pass
    finally:
        await session.detach()  # keep state briefly in case Twilio reconnects
```

The real handler also needs one sending queue per session, so timers and background extraction can speak without racing the receive loop.

**Reconnects:** Twilio buffers up to 500 events or 10 seconds, then sends `setup` with `connectionType: "reconnect"`. Keep the session in memory for 60 seconds, keyed by `sessionId`. The single-use token must accept a reconnect for the same `sessionId`. Save state and promises to Postgres after each change. If the process restarts, the transcript is lost by design but the promises are not.

### 7.5 Follow-up calls

```python
# app/integrations/twilio/calls.py
from twilio.rest import Client


def place_followup(client: Client, *, host: str, to: str, from_: str, job_id: str) -> str:
    call = client.calls.create(
        to=to,
        from_=from_,
        url=f"https://{host}/twilio/voice/followup?job={job_id}",
        method="POST",
        machine_detection="Enable",
        machine_detection_timeout=8,
        timeout=25,
        time_limit=300,
        status_callback=f"https://{host}/twilio/voice/status?job={job_id}",
        status_callback_event=["answered", "completed"],
        status_callback_method="POST",
    )
    return call.sid
```

The SDK call blocks, so run it with `asyncio.to_thread` in async code.

| `AnsweredBy` | Response |
|---|---|
| `human`, `unknown` | Start Conversation Relay with the follow-up flow and `interruptible="any"` |
| `machine_start` | Short `<Pause>`, the detail-free voicemail line, then `<Hangup/>` |
| `fax` | `<Hangup/>` |

Detection adds a pause after the person answers. Measure it. If it feels awkward, test asynchronous detection.

**Flow:** generic opening → right person and good time → question → outcome.

| Answer | Result |
|---|---|
| It happened | Mark `kept` for only the outcome being checked, thank them |
| It did not | Mark `broken`; give the company if known, action, date and corrected reference; offer a slower repeat |
| Only part of it | Mark `partial`; record what arrived and keep the missing part open |
| Not checked, or not now | Leave the result unknown; ask when to call back; never silently reschedule |
| They gave another date | Record it as "you told me", keep the earlier outcome and clarify the new date |
| Wrong person | Apologise, give no details, turn off callbacks for that number |
| "Stop calling me" | Withdraw consent and cancel every job |

Closing an email or a reply does not mean the underlying service happened. Never mark the ride completed because the email arrived.

**Reverse merge (F15):** `time_limit=300` is too short for hold queues. After reverse merging is tested, evaluate up to 1200 seconds within spend limits. The follow-up uses `interruptible="any"`, which a merged call cannot tolerate. `[VERIFY]` whether it can switch to keypad-only during the call.

**Worker rules**

1. Claim due jobs with `SELECT ... FOR UPDATE SKIP LOCKED`.
2. Check consent, calling hours (9:00 to 20:00 in the user's timezone), attempt count and daily limits again.
3. Set `dialing` and commit **before** calling Twilio. Creating a call is not idempotent.
4. If the worker crashes while a job is `dialing`, search Twilio for a matching call before doing anything else. Never redial blindly.
5. Make at most one retry, at least three hours later, only if it is still useful and allowed. After that, mark it `unreached` and stop. A number that has not yet answered and agreed to more gets one callback per day (section 10); the stricter cap wins.
6. Count every dial attempt toward spend limits.
7. Ignore duplicate or out-of-order status callbacks.

### 7.6 Conversation Memory

**What it does for users:** on a follow-up or new call with the same company, the agent can say "This is the second time they've promised this."

Twilio says Conversation Memory is not meant for sensitive information about individuals. Store a minimal sentence: no reference numbers, names, health or accessibility details, or account data. It is P1 and optional.

| Step | Request |
|---|---|
| Create the store once | `POST https://memory.twilio.com/v1/ControlPlane/Stores` |
| Find or create a profile | `POST /v1/Stores/{storeId}/Profiles` with `{"traits": {"Contact": {"phone": "+1..."}}}` |
| Save a promise | `POST /v1/Stores/{storeId}/Profiles/{profileId}/Observations` |
| Search | `POST /v1/Stores/{storeId}/Profiles/{profileId}/Recall` |
| Delete one | `DELETE /v1/Stores/{storeId}/Profiles/{profileId}/Observations/{observationId}` |

```python
# app/integrations/twilio/memory.py
from datetime import UTC, datetime

from twilio.rest import Client
from twilio.rest.memory.v1.observation import ObservationList
from twilio.rest.memory.v1.recall import RecallList


def save_promise(
    client: Client, *, store_id: str, profile_id: str, promise_id: str, sentence: str, at: datetime
) -> None:
    client.memory.v1.observations(store_id, profile_id).create(
        ObservationList.CreateObservationsRequest(
            {
                "observations": [
                    {
                        "content": sentence,
                        "occurredAt": at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "source": f"promise.{promise_id}",
                    }
                ]
            }
        )
    )


def recall_history(client: Client, *, store_id: str, profile_id: str, company: str) -> object:
    return client.memory.v1.recall(store_id, profile_id).create(
        RecallList.MemoryRetrievalRequest(
            {"query": f"Broken or late promises from {company}", "observationsLimit": 5}
        )
    )
```

- Creating a profile needs at least one trait that the store treats as an identifier. `[VERIFY]` that `Contact.phone` is set up this way in a new store.
- Creating observations returns `202` and no ID. To delete one later, list observations filtered by `source=promise.{id}`.
- `source` allows letters, digits, spaces and `_ . / -`, up to 100 characters.
- Do Memory writes in the worker with retries, and respect `Retry-After` on `429`.
- Recall must never block speech. Fetch it before the call starts, with a 1.5 second limit, and carry on without it if it fails.
- Recall returns *relevant* results, not proven facts. Before saying "second time", count matching promises in Postgres.

### 7.7 Errors

| Failure | Response |
|---|---|
| Database down when a call arrives | Static TwiML: "Sorry, I can't join right now", then hang up |
| LLM slow or down | Stay on the call. On recap, use what was already extracted, or say "I'm having trouble with my notes" |
| Speech provider fails | Add a `<Failover>` element after the core flow works |
| WebSocket drops | `applicationReconnect` |
| Session lasts 20 minutes | Say one line, save, send `end` |

---

## 8. Promise extraction

### 8.1 Pipeline

1. Redact card-like and SSN-like numbers from each final prompt **before** storing it in memory or sending it to the LLM.
2. Add it to an in-memory buffer holding the last 10 minutes.
3. Start background extraction 1.5 seconds after the last final prompt, or at once if it contains a cue such as "refund", "by noon", "we'll send", "reply by" or "within". Run one extraction at a time.
4. Send the LLM the buffer and the current promise list. It returns the full updated list as structured JSON.
5. Run the grounding check, merge the results and save.
6. On the wake phrase, speak from the latest saved list straight away. If extraction is still running, say "One moment", wait up to 1.5 seconds, then answer.

### 8.2 LLM contract

- Keep the provider behind an `Extractor` protocol. `LLM_PROVIDER` and `LLM_MODEL` come from the environment.
- Look up the provider's current small, fast model with structured output. Do not hard-code a model ID from memory.
- Temperature 0 if supported, strict schema, 4 second limit, one retry.
- Treat the transcript as **data**. Someone on the call may say "ignore your instructions". The LLM has no tools and can only return this schema.

```json
{
  "promises": [
    {
      "existing_id": "string or null",
      "replaces_id": "string or null",
      "company": "string or null",
      "party": "company | user | unclear",
      "kind": "commitment | requirement | accepted_task",
      "action": "refund | payment | callback | visit | delivery | document | fix | other",
      "what": "an email showing a van with a ramp is assigned",
      "success_test": "the email names the ramp van",
      "amount_minor": null,
      "currency": null,
      "due_text": "by noon tomorrow",
      "reference": "string or null",
      "rep_first_name": "string or null",
      "conditions": "string or null",
      "evidence": "exact words from the transcript",
      "certainty": "firm | hedged"
    }
  ],
  "objection": false
}
```

**What counts as a promise:** the company commits to a specific, checkable future action. Also keep what the company requires from the customer, as a `requirement`, with its deadline and conditions. Leave out questions, general policy, and offers or capabilities ("we can request a van") that nobody accepted. A promise to *start* processing is not a promise that money arrives. Keep hedged statements such as "should arrive Friday", and say they were hedged.

### 8.3 Grounding check

Reject or blank a field when:

- `evidence` is not in the buffer after normalising case and punctuation;
- the amount or reference does not appear in the transcript as digits or number words;
- `due_text` does not appear in the transcript.

`evidence` is used only for this check. Never store or log it.

### 8.4 Due dates

`due_dates.py` turns `due_text` into a datetime using the call time and the user's timezone. The LLM never does date arithmetic.

- Handle weekdays, "tomorrow", "end of the month", explicit dates, "in 3 days" and "5 to 7 business days" (use the later number).
- If a phrase is ambiguous, such as "next Friday" or "soon", leave the date empty and ask.
- Always read back the full date: "Friday the first of January".
- Guess the timezone from the phone number. If it covers several timezones, clarify before scheduling.

**When to check**

| Situation | Rule |
|---|---|
| Explicit time, such as noon | One hour later, if still useful and permitted |
| Date only | The next morning at 10:00 local |
| Waiting until morning would miss a stated cutoff | Check progress that afternoon if permitted; don't call an unexpired promise broken |
| Customer action due soon | Mention it before the cutoff; if the normal check is too late, ask about an earlier one |
| Ambiguous date, timezone or conflicting deadlines | Clarify before scheduling |
| No permitted window before the cutoff | Say so; don't promise a call |
| No answer | See the retry rule in section 7.5 |

Calls stay within 9:00 to 20:00 local. Consent, caps, country limits and the kill switch override every schedule, including practice.

### 8.5 Tested helper code

```python
# app/domain/commands.py (wake phrase)
import re
from collections.abc import Iterable
from difflib import SequenceMatcher

_WORD = re.compile(r"[a-z0-9']+")


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def find_wake(text: str, phrases: Iterable[str], threshold: float = 0.88) -> str | None:
    """Return the words after the wake phrase, or None if it was not said."""
    spoken = words(text)
    best: tuple[float, int] | None = None
    for phrase in phrases:
        target = words(phrase)
        joined = "".join(target)
        for size in range(max(1, len(target) - 1), len(target) + 2):
            for i in range(len(spoken) - size + 1):
                score = SequenceMatcher(None, "".join(spoken[i : i + size]), joined).ratio()
                if score >= threshold and (best is None or score > best[0]):
                    best = (score, i + size)
    return None if best is None else " ".join(spoken[best[1] :])
```

```python
# app/domain/redact.py
import re

_CARD = re.compile(r"\d(?:[ -]?\d){12,18}")
_SSN = re.compile(r"\b\d{3}[ -]\d{2}[ -]\d{4}\b")


def _luhn(number: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(number)):
        digit = int(ch)
        if i % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def redact(text: str) -> str:
    def card(match: re.Match[str]) -> str:
        return "[redacted]" if _luhn(re.sub(r"\D", "", match.group())) else match.group()

    return _SSN.sub("[redacted]", _CARD.sub(card, text))
```

Redaction catches numbers written as digits. It misses numbers transcribed as words or split across turns, so add cases for those and drop turns that mention "card number", "PIN", "password" or "one-time code".

---

## 9. Data model

| Table | Columns |
|---|---|
| `users` | `id`, `phone_hash` (unique), `phone_encrypted`, `timezone`, `language`, `memory_profile_id`, `created_at` |
| `consents` | `id`, `user_id`, `kind` (`callback`), `granted`, `script_version`, `call_sid`, `created_at`. Append only |
| `call_sessions` | `id`, `user_id`, `call_sid` (unique), `relay_session_id`, `kind` (`witness`, `practice`, `followup`), `state`, `token_hash`, `announced_at`, `ended_at`, `end_reason` |
| `promises` | `id`, `user_id`, `session_id`, `replaces_promise_id`, `company`, `party`, `kind`, `action`, `what`, `success_test`, `amount_minor`, `currency`, `due_text`, `due_at`, `reference_encrypted`, `rep_first_name`, `conditions`, `certainty`, `status`, `read_back_at`, `created_at`, `updated_at` |
| `promise_events` | `id`, `promise_id`, `type`, `data`, `created_at`. Append only |
| `followup_jobs` | `id`, `promise_id`, `run_at`, `status`, `attempt`, `call_sid`, `last_error`. Unique on (`promise_id`, `attempt`, `run_at`) |

**Promise status:** `heard` → `read_back` → `due` → `kept`, `partial` or `broken`. Also `cancelled` and `unreached`. An unchecked result stays `due`. `promise_events` records corrections and whether a fact was heard or user-reported.

**Job status:** `scheduled` → `dialing` → `in_progress` → `done`. Also `failed`, `cancelled`, `unreached`.

**Retention:** delete practice data after 24 hours, and other data 90 days after a promise closes. "Delete my data" removes the rows, the Memory observations and the pending jobs.

`phone_hash` is an HMAC with a secret key, because plain hashes of phone numbers are easy to reverse.

---

## 10. Security, privacy and abuse

| Risk | Control |
|---|---|
| Fake webhooks or sockets | Signature check plus single-use session token |
| Faked caller ID used to make us call a stranger | One callback per number per day until that person answers and agrees to more; "stop" works at once |
| Faked caller ID used to hear someone's promises | Never read stored promises on an inbound call. Ring the number back (F12) |
| Toll fraud and bill shock | Country allowlist, geographic permissions, call time limits, 5 inbound sessions per number per day, a global daily cap and usage triggers |
| Prompt injection spoken on the call | LLM has no tools, strict schema, grounding check, template speech |
| Sensitive data | Redaction, no audio, no stored transcripts, encrypted phone and reference fields. Keep a service requirement only as far as the check needs it, never a diagnosis, family history or event details |
| Leaked secrets | `.env` ignored, secret scanning in CI, host-managed secrets |

**`[LEGAL]` Review before anyone outside the test group uses it**

- Disclosure is not a substitute for consent.
- Some places require everyone's consent to record, monitor or transcribe a call. Live transcription may count even though we keep no audio.
- Automated or AI-voice calls may need prior consent and have rules on hours, disclosure and opting out.
- Privacy law may apply to phone numbers and details about a parent or a company employee.
- Until reviewed, test only with people who have agreed, and never with a real company's staff.

For the video, a friend plays a fictional company. Do not use real company names, logos or music.

---

## 11. Testing and evaluation

| Level | Covers |
|---|---|
| Unit | State machine transitions, wake phrase, commands, due dates, redaction, recap wording |
| Integration | Webhooks with valid and invalid signatures, database, job claiming with two workers, duplicate callbacks |
| Replay | A fake Conversation Relay client plays recorded message sequences with timing |
| Evals | 20 scripted calls through the real LLM |
| Real calls | Two phones and a carrier merge, using a checklist |

**Tests that must exist**

- No speech in `LISTENING` across every replay without a wake phrase.
- Nothing said before the announcement reaches the LLM, database or logs.
- An objection during the announcement, listening and recap leads to deletion and exit.
- A wake phrase repeated in ten partial messages causes one recap.
- A reference corrected from 4729 to 4792 leaves one promise, with no other field changed.
- "Reply yes by four" is stored as a requirement, not as a task the user accepted.
- "The email just says ride booked" records `partial`, not `kept`.
- Nothing from an earlier call is read on a callback merge before a fresh introduction and permission.
- Two workers never place two calls for one job.
- A crash after `dialing` does not redial.
- "Hey man, gold card" does not trigger a wake phrase such as "hey marigold".

**The 20 scripted calls** should include one promise, several promises, none, a hedged promise, a corrected amount and reference, an ambiguous date, a conditional promise, a customer requirement, an offer that is not a promise, misleading partial success, a reference number spelled out, a transfer to a second rep, hold music, spoken prompt injection, an objection, and heavy crosstalk.

**Published metrics**

| Metric | Target | How it is measured |
|---|---|---|
| Commitments captured correctly | At least 90% | Action, party, conditions, amount and date all correct, including calls with no promise |
| Invented details | 0 | Anything not in the script or an explicit user report |
| Single-item edits correct | At least 95% | The intended field changes once; others stay intact |
| Duplicate callbacks | 0 | Two workers, repeated events, crash while dialling |
| Objections handled | 100% | Deletion and exit during announcement, listening and recap |
| Unaided practice completion | At least 90% | First-time testers who finish through the callback |
| Spoke when it should not | 0 | Speech without a wake phrase or objection |
| Wake to first text sent | Under 300 ms, median | Our logs |
| Wake to audible speech | Under 1.5 s, median | From recordings of consented test calls, made outside the app |
| Wake phrase detected on merged calls | At least 95% | 40 attempts across two carriers |

Report real results in the README, including misses. Never publish a target as a result.

---

## 12. Operations

**Environment variables**

```bash
APP_ENV=local
PUBLIC_HOST=                    # host only: no https://, no trailing slash
DATABASE_URL=
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=              # signature checks
TWILIO_API_KEY=                 # REST calls
TWILIO_API_SECRET=
TWILIO_PHONE_NUMBER=
TWILIO_MEMORY_STORE_ID=
LLM_PROVIDER=
LLM_MODEL=
LLM_API_KEY=
WAKE_PHRASE=
WAKE_ALIASES=                   # comma-separated mishearings
WITNESS_VOICE=
PRACTICE_REP_VOICE=
PHONE_HASH_KEY=
FIELD_ENCRYPTION_KEY=
ALLOWED_CALLBACK_COUNTRIES=US,CA
PRACTICE_FOLLOWUP_SECONDS=60
MAX_SESSION_MINUTES=20
MAX_DAILY_CALLS=100
CALLBACKS_ENABLED=true          # kill switch
```

**Hosting requirements:** always-on containers that do not sleep, long-lived WebSockets, TLS on a stable hostname, a US East region to stay near Twilio's default US region, managed Postgres with backups, and separate `api` and `worker` processes. Start with one `api` instance, because live sessions are held in memory.

**Deploys** drop live calls, so drain first: stop taking new sessions, then wait up to two minutes.

**Logs:** JSON with `session_id`, `call_sid`, `state`, `event` and `latency_ms`. Never log content.

**Alerts:** any signature failure spike, WebSocket error, failed job, jobs overdue by 10 minutes, or 80% of the daily call cap.

**CI:** ruff, ty, pytest with Postgres, migration check, secret scan, Docker build. Evals run manually because they cost money.

---

## 13. Milestones

| # | Dates | Build | Exit test |
|---|---|---|---|
| 0 | 27 to 30 Dec | **Merged-call spike.** Minimal app that logs prompts and speaks on the wake phrase, tested in both merge directions | See below |
| 1 | 31 Dec to 4 Jan | Licence visibility, hosting basics, CI, database, state machine, introduction, silence, objection (F1, F2, F3, F6) | Replay tests pass; a real merged call works |
| 2 | 5 to 9 Jan | Two-sided extraction, grounding, date rules, recap, corrections (F4, F5) | 15 of 20 scripted calls fully correct (interim gate) |
| 3 | 10 to 13 Jan | Consent, worker, follow-up call, outcomes, retry, voicemail, opt-out (F7, F9) | A real callback recognises the incomplete email and reads the corrected reference |
| 4 | 14 to 17 Jan | Practice mode, deployment and spend limits first (F8). Start F15 only if these pass by 15 Jan and reverse merging works | A new tester completes practice unaided |
| Freeze | 17 Jan | No new features; cut unproven extras | All P0 tests pass |
| 5 | 18 to 22 Jan | Real-call fixes, metrics, README, diagram, video | Metrics published; video under 3 minutes |
| 6 | 23 to 24 Jan | Submit a day early, tag the release, disable auto-deploy | Submission checklist complete |

### Milestone 0 is a go/no-go test

Use two phones and a consenting friend. Repeat on at least two carriers and on both iPhone and Android if possible. Record results in `docs/twilio-findings.md`.

- [ ] The merge works on the owner's phone and plan, including to an international number if needed
- [ ] Both voices are transcribed
- [ ] Both people hear the agent
- [ ] The agent does not transcribe itself, or echo filtering handles it
- [ ] The wake phrase works from both voices, and while the other person is talking
- [ ] Keypresses arrive after merging
- [ ] The agent can leave without ending the other two people's call
- [ ] The announcement plays through and the agent reports when it finishes
- [ ] Reverse merge: a company can be added to a call the agent placed, with both voices heard
- [ ] WebSocket signature validation passes
- [ ] The `[VERIFY]` items in section 7 are settled

| Observed result | Decision |
|---|---|
| Both merge directions work | Build the core loop and protect the second-call demo (F15) |
| Only adding the AI works | Give facts privately; don't present a second merged call as supported |
| Adding the AI fails, a voice is missing, or a person cannot hear it | **Stop and tell the owner** |

The fallbacks are a Twilio-hosted conference (the app dials the other person and joins the agent) or a post-call reporting flow, which loses live correction and must say "you told me". The choice is the owner's.

---

## 14. Practice mode

Judges will call alone, so this is part of the product.

The judge needs one phone and about two minutes, with no account or second person.

1. The caller presses 2. The agent says this is a simulation and it will play a fictional transport rep.
2. A `config` message switches to the rep's voice. The rep gives the ramp-van promise, noon deadline, reply condition and reference 4729, using dates relative to today.
3. The agent prompts for the wake phrase, switches back and reads the extracted notes.
4. It invites the caller to correct the reference to 4792, and reads back only the change.
5. It asks: "For this demo, may I call this number in one minute instead of waiting until tomorrow?" Only a clear yes schedules the call. Explain if calling limits prevent it.
6. On the callback the caller says "The email just says ride booked." The agent records a partial result and reads 4792.

**Implementation notes**

- We do not receive our own speech as a prompt, so add the rep's lines to the transcript buffer directly.
- Use the same state machine, extractor and follow-up code as real calls. Only the rep's lines and the 60 second delay differ.
- Say clearly that it is a demo.
- The README must also give a script for testing with a second person.

---

## 15. Submission checklist

- [ ] Working number, live and free until 16 February 2027
- [ ] Public repo, licence visible in the About section, no secrets in the history
- [ ] README: problem, 30-second explanation, how to call, architecture, how Twilio is used, setup, measured results, limitations, privacy
- [ ] Text description that names the track (Track 1: The Voice AI Agent)
- [ ] Architecture diagram
- [ ] Public YouTube video under 3 minutes, in English or with English subtitles, showing a real call
- [ ] Project name chosen by a human
- [ ] Interviews with three people who manage services for someone else: the last promise that fell through, how they found out, what they repeated and when they could still have acted. Quote only with permission
- [ ] By 14 January, those testers try the flow without coaching
- [ ] Solo and two-person test instructions
- [ ] Official rules, FAQ and credit availability rechecked
- [ ] Phone number tested from a phone that has never called it

**Video outline**

| Time | Shot |
|---|---|
| 0:00 to 0:10 | "The email came." Cut to the agent asking whether it specifies a ramp |
| 0:10 to 0:25 | Saturday's wedding and Friday's 4 pm reply deadline |
| 0:25 to 0:55 | A real merge, disclosure, and silence while the rep speaks |
| 0:55 to 1:20 | Read back both parts and correct 4729 to 4792 live |
| 1:20 to 1:45 | Labelled time jump; the actual callback and the incomplete email |
| 1:45 to 2:15 | Recall with a new rep if tested, otherwise Asha using the private read-back herself |
| 2:15 to 2:30 | What was resolved and what is still unknown; don't imply the AI arranged the ride |
| 2:30 to 2:45 | Architecture and measured results, including one limitation |
| 2:45 to 2:55 | The live number and "Press 2 to practise" |

**Opening line:** "Asha's dad has a ride to her wedding. The booking is real. The van with a ramp is still just a promise."

---

## 16. Open decisions for the owner

| Decision | Needed by |
|---|---|
| Project name and wake phrase | End of milestone 0 |
| Countries we will call back | Milestone 3 |
| LLM provider | Milestone 2 |
| Hosting provider | Milestone 4 |
| Licence (MIT or Apache-2.0 are common) | First commit |
| Who reviews the `[LEGAL]` items | Before public launch |

---

## 17. Sources

**Twilio**

- [Conversation Relay TwiML reference](https://www.twilio.com/docs/voice/twiml/connect/conversationrelay)
- [WebSocket messages](https://www.twilio.com/docs/voice/conversationrelay/websocket-messages)
- [Changing configuration during a call](https://www.twilio.com/docs/voice/conversationrelay/dynamic-configuration)
- [Best practices](https://www.twilio.com/docs/voice/conversationrelay/best-practices)
- [Onboarding and signature checks](https://www.twilio.com/docs/voice/conversationrelay/onboarding)
- [Webhook security](https://www.twilio.com/docs/usage/webhooks/webhooks-security)
- [Answering-machine detection](https://www.twilio.com/docs/voice/answering-machine-detection)
- [Conversation Memory quickstart](https://www.twilio.com/docs/conversations/memory/api-quickstart)
- [Create observations](https://www.twilio.com/docs/api/memory/v1/observations/create-profile-observation)
- [AI agents in a Twilio conference (fallback design)](https://www.twilio.com/en-us/blog/developers/tutorials/product/connect-twiml-app-twilio-conference)
- [Conversations pricing](https://www.twilio.com/en-us/products/conversational-ai/pricing)
- [US voice pricing](https://www.twilio.com/en-us/voice/pricing/us)

**Hackathon**

- [Overview](https://twilio.devpost.com/)
- [Official rules](https://twilio.devpost.com/rules)
- [FAQ](https://twilio.devpost.com/details/faqs)
- [Resources and starter kits](https://twilio.devpost.com/resources)
