# {{PROJECT_NAME}}

**A promise made. A promise kept?**

An AI witness you merge into an important phone call. Ask it to read back what each side needs to do. It calls you when you can check the result and gives you the exact details for the next conversation.

Built for the Twilio Voice AI Hackathon, Track 1: The Voice AI Agent.

> **Status: milestone 0, the merged-call spike.** This build answers a call, waits silently, and speaks only on the wake phrase, an objection or a keypress. It extracts nothing and stores nothing. Its purpose is to prove that a carrier merge works with Twilio Conversation Relay before the real product is built. Everything under [The product](#the-product) is planned, not shipped.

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
    T <--> R[Conversation Relay]
    R <-->|WebSocket| S[FastAPI session]
    S -->|After disclosure| E[Redaction and AI extraction]
    E --> G[Grounding and date checks]
    G --> D[(PostgreSQL)]
    D --> S
    D --> W[Follow-up worker]
    W -->|Consent and limits checked| T
    W -.->|Optional minimal history| M[Conversation Memory]
```

This is the target design. The spike implements the call path from the phone to the FastAPI session.

## What the spike does

| You do | The agent does |
|---|---|
| Call the Twilio number | Says: "I'm ready. Merge me in, then say *wake phrase*, introduce yourself." |
| Say *wake phrase*, introduce yourself (or press 1) | Plays the AI announcement once |
| Say *wake phrase* (or *wake phrase*, recap) | Says "I haven't heard a specific promise yet." (extraction comes in milestone 2) |
| Say *wake phrase*, leave (or press 9), or object | Says one sentence and ends its own leg of the call |
| Anything else | Stays silent and logs metadata |

Logs are JSON lines on stdout. They record event names, timings, word counts and flags, never the words spoken, phone numbers or tokens.

## Run it locally

The [frontend](./frontend/) and [backend](./backend/) run independently. Shared documentation lives in [docs](./docs/).

### Frontend: interactive preview

Open [frontend/index.html](./frontend/index.html) in a browser and select **Try the demo**. The wedding ride call uses fictional data and scripted choices, and the witness's notes update beside it. **Read it aloud** appears when the browser has an English voice installed on the device. The page does not access the microphone, place calls, store responses or require the API. No build or package installation is needed. For static hosting, publish only the `frontend` directory.

To serve it locally instead, run this from the repository root and open <http://127.0.0.1:5500>:

```bash
uv run --project backend python -m http.server 5500 --bind 127.0.0.1 --directory frontend
```

### Backend: merged-call spike

Requirements: [uv](https://docs.astral.sh/uv/) (uses the project's [Python 3.15.3 pin](./backend/.python-version)), a tunnel that gives a public HTTPS host (for example ngrok or Cloudflare Tunnel), and an upgraded Twilio account with the AI addendum accepted (`AGENTS.md` section 6).

```bash
cd backend
uv sync
cp .env.example .env        # fill in PUBLIC_HOST, TWILIO_AUTH_TOKEN and WAKE_PHRASE
uv run python run.py         # add --reload while developing
```

Point the tunnel at port 8080, then set the number's webhooks in the Twilio Console:

- A call comes in: `POST https://<PUBLIC_HOST>/twilio/voice/inbound`
- Call status changes: `POST https://<PUBLIC_HOST>/twilio/voice/status`

`PUBLIC_HOST` must be exactly the host Twilio calls, or every signature check fails with `403`.

## Checks

Run from `backend`:

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run ty check
```

## The go/no-go test

Follow `AGENTS.md` section 13 with two phones and a consenting friend, and record results in [docs/twilio-findings.md](./docs/twilio-findings.md). Test both directions: adding the AI to your call, and adding a company to a call with the AI. Try speech setups A, B and C with `SPEECH_SETUP`.

## Limitations and privacy

- Carrier merging is not yet verified on real calls, and support varies.
- Both voices arrive as one stream, so the agent says "I heard" and cannot prove who spoke. Its notes are a reminder, not legal proof.
- The design stores promises, not audio or transcripts.
- Telling people about the AI is not the same as legal consent. Until reviewed, test only with consenting participants and fictional details.
- No accuracy or latency results have been measured yet.

## Licence

MIT. See `LICENSE`.
