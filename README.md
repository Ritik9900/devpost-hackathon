# {{PROJECT_NAME}}

**A promise made. A promise kept?**

An AI witness you merge into an important phone call. Ask it to read back what each side needs to do. It calls you when you can check the result and gives you the exact details for the next conversation.

Built for the Twilio Voice AI Hackathon, Track 1: The Voice AI Agent.

> **Status: backend built, not yet tested on real calls.** The backend implements the planned flow: silent witness, two-sided notes with live correction, the follow-up call that checks the outcome, practice mode, consent and calling limits. It passes its automated tests, but the milestone 0 go/no-go test on real merged calls has not been run, so nothing here is proven on a phone yet. No accuracy or latency results have been measured.

## The problem

People who handle a parent's services by phone may speak to several representatives about one problem, with no written record of the detail that matters. A calendar reminder says to look for the email. It doesn't check that the email contains what was promised.

## A ride to the wedding

*A fictional scenario.* Asha is getting married on Saturday. Her father uses a wheelchair, and his booked ride lists only a standard car.

1. On Thursday she merges the AI into her call with the transport company.
2. The company promises an email by noon Friday showing that a van with a ramp is assigned. She must reply yes by 4 pm.
3. She asks for a read-back. The representative corrects the reference from 4729 to **4792**, and only that detail changes.
4. On Friday at 1 pm the agent calls her. The email says only "ride booked".
5. The agent records a partial result, not success, and gives her the corrected facts with three hours to act.

## The product

Planned for the hackathon:

- **Silent witness:** announces itself on command, speaks only when asked, and leaves if anyone objects.
- **Two-sided notes:** what the company will do, what you must do, the deadlines and the reference, with live correction.
- **A callback that checks the outcome:** kept, partly kept or broken, only with your consent.
- **Solo practice:** one phone, about two minutes, no account.
- **Recall in the next call:** read a prior promise back to a new representative, if adding a company to a callback proves reliable.

It does not book rides, read inboxes, record audio, identify speakers, negotiate or give advice. The full brief is in [docs/refined-idea.md](./docs/refined-idea.md).

## How Twilio powers it

```mermaid
flowchart LR
    U[Caller] <-->|Carrier merge| C[Company]
    U <-->|Phone call| T[Twilio Programmable Voice]
    T <-->|Media Streams| R[Gemini Live: one session listens, one reads lines aloud]
    R <--> S[FastAPI session]
    S -->|After disclosure| E[Redaction and AI extraction]
    E --> G[Grounding and date checks]
    G --> D[(PostgreSQL)]
    D --> S
    D --> W[Follow-up worker]
    W -->|Consent and limits checked| T
    W -.->|Optional minimal history| M[Conversation Memory]
```

The backend implements this design. Conversation Memory is optional and off unless a store is configured.

**How the witness speaks.** By default (`WITNESS_VOICE_ENGINE=gemini`) the call's audio reaches the backend through Twilio Media Streams. One Gemini Live session only transcribes; its own replies are thrown away. A second session only reads aloud the line the backend gives it, and its audio reaches the call only while a line was asked for. Every line still comes from a template, never from the model: if what the voice says drifts from the template, the line is cut off. Set `WITNESS_VOICE_ENGINE=relay` to use Conversation Relay instead; it is also used whenever Gemini isn't configured. With Gemini, call audio is sent to Google, so use a paid tier or Vertex AI and include this in the privacy review.

## What the backend does

| You do | The agent does |
|---|---|
| Call the Twilio number for the first time | Asks whether it may call you back when a promise is due |
| Merge it in and say *wake phrase*, introduce yourself (or press 1) | Plays the AI announcement once, then listens silently |
| Talk with the company | Stays silent, and notes promises only after the announcement |
| Say *wake phrase*, what did you get? | Reads back what each side must do, by when, and the reference |
| Correct a detail within twelve seconds | Changes that one field and reads back only the change |
| Object, or say *wake phrase*, leave (or press 9) | Says one sentence and leaves; after an objection its notes are deleted |
| Press 2 | Practice mode: a fictional rep, a read-back, a correction and a real callback a minute later |
| Hang up | A callback is scheduled for when you can check the promised result |

Logs are JSON lines on stdout. They record event names, timings, counts and flags, never the words spoken, phone numbers, references or tokens.

## Run it locally

The [frontend](./frontend/) and [backend](./backend/) run independently. Shared documentation lives in [docs](./docs/).

### Frontend

A React app in [frontend](./frontend/). It runs in two modes, set by `VITE_BACKEND` in `frontend/.env`:

- `preview` (default): everything is simulated in the browser and nobody is dialled.
- `live`: accounts, test calls and promises come from the backend. The dev server forwards `/api` to the backend on port 8080.

```bash
cd frontend
npm install
npm run dev                        # http://localhost:5173
npm run check                      # lint, tests and production build
```

### Backend

Requirements: [uv](https://docs.astral.sh/uv/) (uses the project's [Python 3.15.3 pin](./backend/.python-version)), Docker for local Postgres, a tunnel that gives a public HTTPS host (for example ngrok or Cloudflare Tunnel), and an upgraded Twilio account with the AI addendum accepted (`AGENTS.md` section 6).

```bash
cd backend
uv sync
cp .env.example .env               # fill in the values; it explains how to generate the two keys
docker compose up -d db            # local Postgres
uv run alembic upgrade head        # create the tables
uv run python run.py --reload      # API on 127.0.0.1:8080
uv run python -m app.worker        # in a second terminal: places follow-up calls
```

Point the tunnel at port 8080. `uv run python scripts/setup_twilio.py` prints what it would change on the number; add `--apply` to set the webhooks:

- A call comes in: `POST https://<PUBLIC_HOST>/twilio/voice/inbound`
- Call status changes: `POST https://<PUBLIC_HOST>/twilio/voice/status`

`PUBLIC_HOST` must be exactly the host Twilio calls, or every signature check fails with `403`. With `APP_ENV=local` the API runs without an LLM, which is enough to test merging, the announcement, silence and leaving; recaps then say nothing was heard.

### Test calls with three numbers

Test calls let someone try the whole flow from the website, with no real company and no second person:

| Number | Who answers | How |
|---|---|---|
| `TWILIO_PHONE_NUMBER` | The witness | The same as on a phone call: Gemini Live reading template lines, or Conversation Relay |
| `SIM_REP_NUMBER` | A fictional company representative | Media Streams to a Gemini Live voice |
| `SIM_CUSTOMER_NUMBER` | A fictional caller, when nobody speaks from the browser | Media Streams to a Gemini Live voice |

A Twilio conference joins the lines, instead of a phone's merge button. The caller is either the signed-in browser (Twilio Voice SDK, through a TwiML App) or the simulated caller, with the browser listening muted. The witness's follow-up rings the browser, or the simulated caller, about a minute after the call. Only one test call runs at a time, each account gets five a day, and only our own numbers and `SIM_ALLOWED_CALLERS` reach a Gemini voice. Each simulated voice says it is simulated if anyone sincerely asks.

To set it up: buy the two extra numbers, fill in the `GEMINI_*`, `SIM_*`, `ADMIN_EMAILS` and `TWILIO_TWIML_APP_SID` values, create a TwiML App whose voice URL is `https://<PUBLIC_HOST>/twilio/voice/browser`, then run `scripts/setup_twilio.py`. It points all three numbers at the app.

The website also has:

- **A dashboard for admins.** For each person: what the witness will check, when the next call is, how the last one went, and buttons to follow up now or cancel the check. Phone numbers are masked, real callers' references are shortened, and never what anyone said. Each view is logged.
- **Call me now** on the promises page. Instead of waiting for the planned check, the witness calls straight away. The same consent, calling hours and daily limits apply, and it replaces the planned check rather than adding a second call.
- **A "by phone" page.** Someone who used the witness on a phone call gets a one-time code read out on a call to that number, then sees their promises for 30 minutes.

## Checks

Run from `backend`:

```bash
uv run pytest                      # unit, integration and replay tests
uv run ruff check . && uv run ruff format --check . && uv run ty check
uv run python -m evals.run         # 20 scripted calls through the real LLM (costs money)
```

Set `TEST_DATABASE_URL` to a Postgres URL to also run the test that two workers never dial the same job.

## The go/no-go test

Follow `AGENTS.md` section 13 with two phones and a consenting friend, and record results in [docs/twilio-findings.md](./docs/twilio-findings.md). Test both directions: adding the AI to your call, and adding a company to a call with the AI. Try speech setups A, B and C with `SPEECH_SETUP`.

## Limitations and privacy

- Carrier merging is not yet verified on real calls, and support varies.
- Both voices arrive as one stream, so the agent says "I heard" and cannot prove who spoke. Its notes are a reminder, not legal proof.
- The design stores promises, not audio or transcripts.
- Telling people about the AI is not the same as legal consent. Until reviewed, test only with consenting participants and fictional details.
- No accuracy or latency results have been measured yet: the evals and real-call tests have not been run.

## Licence

MIT. See `LICENSE`.
