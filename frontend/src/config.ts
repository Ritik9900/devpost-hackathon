/**
 * Everything here ends up in the public bundle. Never read a Twilio token, API key or any
 * other secret through a VITE_ variable.
 */
const env = import.meta.env;

function text(value: string | undefined, fallback: string): string {
  return value?.trim() || fallback;
}

export const config = {
  appName: text(env.VITE_APP_NAME, 'AI call witness'),
  /**
   * preview: everything runs in this browser and nobody is dialled.
   * live: accounts, test calls and promises come from the backend, which joins three Twilio
   * numbers into one call: the witness and two simulated people voiced by Gemini.
   */
  backend: env.VITE_BACKEND === 'live' ? ('live' as const) : ('preview' as const),
  /** Where the backend's /api is. The dev server proxies /api, so the default works locally. */
  apiBase: text(env.VITE_API_BASE, '/api'),
  /** Chosen by the project owner. Shown in brackets until it is set. */
  wakePhrase: text(env.VITE_WAKE_PHRASE, '[wake phrase]'),
  numbers: {
    from: text(env.VITE_FROM_NUMBER, '+1 415 555 0142'),
    to: text(env.VITE_TO_NUMBER, '+1 415 555 0178'),
    witness: text(env.VITE_WITNESS_NUMBER, '+1 415 555 0196'),
  },
  /** Turning this off shows the "paused" message and stops every follow-up. */
  callbacksEnabled: env.VITE_CALLBACKS_ENABLED !== 'false',
  repositoryUrl: 'https://github.com/Ritik9900/devpost-hackathon',

  followUpSeconds: 60,
  ringSeconds: 45,
  dailyCallLimit: 5,
  maxCallMinutes: 20,
  warnBeforeEndMinutes: 2,
  testDataHours: 24,
  minPasswordLength: 12,
} as const;
