# AI call witness: web app

React 19, TypeScript and Vite. It replaces the old static `frontend/` page.

## Run it

You need Node 22.12 or newer.

```bash
npm install
npm run dev        # http://localhost:5173
```

| Command | What it does |
|---|---|
| `npm run check` | Lint, tests, type check and production build |
| `npm run build` | Writes the site to `dist/` |
| `npm run preview` | Serves `dist/` on this computer |

Copy `.env.example` to `.env` to set the wake phrase and the three Twilio numbers. **Everything in that file is public**, so never put a Twilio token or API key in it.

## What is real and what is simulated

| Part | Now |
|---|---|
| Three-way call | Scripted in the browser. Nobody is dialled |
| Company and witness voices | The browser's own voices, if an English one is installed. Otherwise captions only |
| Your microphone | Real level meter. On a call it notices *that* you spoke, not *what* you said, and nothing is recorded or sent |
| Typed remarks | Matched against the same word lists as `backend/app/domain/commands.py` and `objection.py` |
| Follow-up call | Rings in the tab after 60 seconds |
| Accounts and promises | Kept in this browser's storage. Passwords are hashed, but this is **not real security** |
| Measured results | Empty until you fill in `src/pages/hood/measurements.ts` |

## Where things are

```text
src/
├── config.ts          settings and limits
├── domain/            scenarios, scripts, dates and commands (no React, no browser)
├── services/          accounts, calls, voices, storage
│   └── index.ts       the one place that chooses real or simulated services
├── state/             the logged-in user, and their promises and current call
├── hooks/             microphone and countdown
├── components/        shared parts, including auth/SignUpForm and auth/LogInForm
└── pages/             one folder or file per page
```

| Page | Route | Needs an account |
|---|---|---|
| Landing | `/` | |
| Sign up, log in | `/signup`, `/login` | |
| Get ready | `/start` | Yes |
| Set up the call | `/call/new` | Yes |
| Live call | `/call/:id` | Yes |
| Follow-up | `/followup/:id` | Yes |
| Promises | `/promises` | Yes |
| Guide | `/guide` | |
| Under the hood | `/under-the-hood` | |

To add an example call, add an entry to `src/domain/scenarios.ts`.

## Connect the backend

The pages use two interfaces and know nothing about Twilio. Write a class for each, then create them in `src/services/index.ts`.

1. **`AuthService`** in `services/auth.ts`. Hash passwords on the server (Argon2id), keep the session in an `HttpOnly` cookie, and limit repeated attempts.
2. **`CallService`** in `services/calls.ts`. `getState()` returns everything the call screen draws, and `subscribe()` tells it when something changed. Set `kind` to `'live'` and `scripted` to `false`, and the "nobody is dialled" messages disappear.

Then move promises and follow-up times out of `state/WorkspaceProvider.tsx` and onto the server, because a follow-up that lives in a tab stops when the tab closes.

A browser call cannot be merged by a phone network. It needs the Twilio conference listed as a fallback in `AGENTS.md` section 13, and that has not been tested with Conversation Relay yet. Keep the To number fixed on the server: accepting any number from the browser would let anyone place calls on your account.

## Put it online

Serve `dist/` over HTTPS, because the microphone and accounts do not work without it. Send every unknown path to `index.html`, or links such as `/guide` will fail when opened directly.

Fonts are under the SIL Open Font License: see `src/assets/fonts/OFL.txt`.
