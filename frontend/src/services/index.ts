/**
 * The one place that decides which services the app uses. To go live, write classes that
 * implement `AuthService` and `CallService`, and create them here. See README.md.
 */
import type { AuthService } from './auth';
import { BrowserAuth } from './browserAuth';
import type { CallService } from './calls';
import { ScriptedCalls } from './scriptedCall';
import { Speaker } from './speaker';

export const speaker = new Speaker();
export const auth: AuthService = new BrowserAuth();
export const calls: CallService = new ScriptedCalls(speaker);
/** Offered when today's test calls are used up. Always scripted, so it costs nothing. */
export const sampleCalls: CallService = new ScriptedCalls(speaker);

/** True while calls are scripted. The screens use it to say that nobody is dialled. */
export const isPreview = calls.kind === 'scripted';
