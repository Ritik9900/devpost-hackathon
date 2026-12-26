# {{PROJECT_NAME}}

An AI witness you merge into a phone call with a company. It stays silent, reads back what was promised when asked, and calls you when the promise falls due.

> **Status: milestone 0, the merged-call spike.** This build answers a call, waits silently, and speaks only on the wake phrase, an objection or a keypress. It extracts nothing and stores nothing. Its purpose is to prove that a carrier merge works with Twilio Conversation Relay before the real product is built. See `AGENTS.md` section 13.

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

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), a tunnel that gives a public HTTPS host (for example ngrok or Cloudflare Tunnel), and an upgraded Twilio account with the AI addendum accepted (`AGENTS.md` section 6).

```bash
uv sync
cp .env.example .env        # fill in PUBLIC_HOST, TWILIO_AUTH_TOKEN and WAKE_PHRASE
uv run uvicorn app.main:create_app --factory --port 8080
```

Point the tunnel at port 8080, then set the number's webhooks in the Twilio Console:

- A call comes in: `POST https://<PUBLIC_HOST>/twilio/voice/inbound`
- Call status changes: `POST https://<PUBLIC_HOST>/twilio/voice/status`

`PUBLIC_HOST` must be exactly the host Twilio calls, or every signature check fails with `403`.

## Checks

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy app
```

## The go/no-go test

Follow `AGENTS.md` section 13 with two phones and a consenting friend, and record results in `docs/twilio-findings.md`. Try speech setups A, B and C with `SPEECH_SETUP`.

## Licence

MIT. See `LICENSE`.
