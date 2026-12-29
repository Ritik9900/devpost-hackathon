/**
 * The one place that decides which services the app uses. With VITE_BACKEND=live the backend
 * provides accounts, test calls and promises; otherwise everything is simulated in this browser.
 */
import { config } from '../config';
import type { AuthService } from './auth';
import { BrowserAuth } from './browserAuth';
import type { CallService } from './calls';
import { LiveCalls } from './liveCall';
import { ScriptedCalls } from './scriptedCall';
import { ServerAuth } from './serverAuth';
import { Speaker } from './speaker';
import { VoicePhone } from './voicePhone';

export const isLive = config.backend === 'live';

export const speaker = new Speaker();
/** This browser as a phone. Used only when the backend is live. */
export const phone = new VoicePhone();
export const auth: AuthService = isLive ? new ServerAuth() : new BrowserAuth();
export const calls: CallService = isLive ? new LiveCalls(phone) : new ScriptedCalls(speaker);
/** Offered when today's test calls are used up. Always scripted, so it costs nothing. */
export const sampleCalls: CallService = new ScriptedCalls(speaker);

/** True while calls are scripted. The screens use it to say that nobody is dialled. */
export const isPreview = calls.kind === 'scripted';
