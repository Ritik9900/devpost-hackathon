# AI call witness: web app

React 19, TypeScript and Vite. It replaces the old static `frontend/` page.

**For a quick demo**, choose **Try demo** on the home page. Pick a story, review the witness notes and compare both outcomes. Switching stories clears the previous walkthrough. These demos are scripted in both modes. They need no account or microphone, save no promises and never dial anyone. Optional read-aloud uses installed English voices.

The browser preview introduces the witness automatically after you add it with permission. End the call to open a private recap. In Maya’s guest story, a waitlist text leads to an optional, explicitly authorized **simulated** clinic follow-up. Maya joins to confirm an offered slot herself; the witness never books it. Live calls still use their existing introduction and consent flow.

| Share a demo | What the witness checks |
|---|---|
| `/#demo` — Asha, wedding ride | Does the email specify a ramp, or only say “ride booked”? |
| `/?story=insurance#demo` — Daniel, insurance claim | Did the insurer decide, or only ask for more photos? |
| `/?story=appointment#demo` — Maya, doctor's visit | Did the clinic hold the requested slot, or only put her mum on a waitlist? |
| `/?story=refund#demo` — Leo, store refund | Did the full $129 reach the card, or just $89? |

For the full simulator, use the action after a story to carry that scenario into **New call**, or sign in and open it directly. Returning users land on **My promises**. Preview follow-ups require an unchecked-by-default opt-in on each call; live callback consent is handled on the call. The clinic story also works in the signed-in browser preview but is not yet a Twilio scenario.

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

## Preview and live

`VITE_BACKEND` in `.env` chooses the mode. Everything else on the screens is the same.

| Part | `preview` (default) | `live` |
|---|---|---|
| Accounts | Kept in this browser's storage. Not real security | On the backend: Argon2id hashes, an HttpOnly session cookie, rate limits |
| Three-way call | Scripted in the browser. Nobody is dialled | A Twilio conference: you (or a simulated caller), a fictional company voiced by Gemini, and the real witness |
| Company voice | The browser's own voices | Gemini Live, through Twilio Media Streams |
| Your microphone | A level meter only | Your voice joins the call through the Twilio Voice SDK |
| Follow-up call | Rings in the tab after 60 seconds | The witness really calls this browser through Twilio |
| Call me now | Rings in the tab a second later | Asks the backend to call now instead of at the planned time. Consent, hours and limits still apply |
| Promises | In this browser | From the backend |
| By phone, dashboard | Not shown | A one-time-code page for phone callers, and an admin dashboard showing what each person is waiting on, when the next check is, and "follow up now". Phone numbers masked, no words from any call |

`live` needs the backend running with the test-call settings (see the repository README). The dev server forwards `/api` to `VITE_API_PROXY` (default `http://127.0.0.1:8080`), so the session cookie stays same-origin. The Twilio Voice SDK loads only when a live call needs it.

## Where things are

```text
src/
├── config.ts          settings and limits
├── domain/            scenarios, scripts, dates and commands (no React, no browser)
├── services/          accounts, calls, voices, storage
│   └── index.ts       the one place that chooses real or simulated services
├── state/             the logged-in user, and their promises and current call
├── styles/global.css  colours, type scale, spacing and shared motion: change the look here
├── hooks/             microphone, countdown, and what is on screen
├── components/        shared parts, including Header (all navigation) and the auth forms
│   └── ui/            the kit: Icon, Card, PageHeader, Stepper, FeatureList, StatTile and more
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
| My promises | `/promises` | Yes |
| User guide | `/guide` | |
| Technology | `/under-the-hood` | |
| Live follow-up (live) | `/followup/live` | Yes |
| By phone (live) | `/by-phone` | |
| Dashboard (live, admins) | `/dashboard` | Yes |

The public walkthroughs are in `src/pages/landing/stories.ts`. The full simulator uses `src/domain/scenarios.ts`.

## How the backend is connected

The pages use two interfaces and know nothing about Twilio. `src/services/index.ts` picks the implementation:

| Interface | Preview | Live |
|---|---|---|
| `AuthService` | `BrowserAuth` | `ServerAuth` |
| `CallService` | `ScriptedCalls` | `LiveCalls`: starts the test call, joins the browser to the conference and turns the backend's live events into `CallState` |

In live mode, promises and today's call allowance come from `/api/promises` and `/api/calls/limits` (`state/useServerPromises.ts`). The number the browser reaches is fixed on the server, never taken from the page, so the page cannot place calls on the account.

## Put it online

Serve `dist/` over HTTPS, because the microphone and accounts do not work without it. Send every unknown path to `index.html`, or links such as `/guide` will fail when opened directly.

The [Dockerfile](./Dockerfile) does this: it builds the site in `live` mode and serves it with nginx ([nginx.conf](./nginx.conf)), which also forwards `/api` and `/twilio/...` to the backend. Run it with the rest of the app through `docker-compose.yml` at the repository root. Put HTTPS in front of it (a tunnel or load balancer) for anything other than `localhost`.

Fonts are under the SIL Open Font License: see `src/assets/fonts/OFL.txt`.
