import { createContext, use } from 'react';
import type { Scenario } from '../domain/scenarios';
import type { Outcome, PromiseRecord, Twist } from '../domain/types';
import type { CallMode, CallSession } from '../services/calls';

export interface Preferences {
  /** speak uses the microphone. tap needs no microphone. */
  mode: 'speak' | 'tap';
  followUps: boolean;
  sound: boolean;
  microphoneId: string;
}

export interface NewCall {
  scenario: Scenario;
  twist: Twist;
  previous: PromiseRecord | null;
  /** A sample call is scripted and does not count towards the daily limit. */
  sample?: boolean;
  /** Explicit consent for this browser-only follow-up. Live consent is handled on the call. */
  allowFollowUp?: boolean;
  /** Live calls: you speak, or a simulated caller speaks while you listen. */
  mode?: CallMode;
}

export interface Workspace {
  preferences: Preferences;
  setPreferences: (change: Partial<Preferences>) => void;

  promises: PromiseRecord[];
  /** Live: fetch promises again soon, for example after a follow-up call. */
  refresh: () => void;
  removePromise: (id: string) => void;
  clearPromises: () => Promise<void>;

  call: CallSession | null;
  callsLeft: number;
  /** Live: whether the witness can ring this browser. null while it is still finding out. */
  canRing: boolean | null;
  /** Returns the new call's id, or null when today's calls are used up. */
  startCall: (options: NewCall) => string | null;

  followUps: {
    recordResult: (id: string, status: Exclude<Outcome, 'waiting'>, told: string) => void;
    /** The phone is ringing, so the timer has done its job. */
    ringing: (id: string) => void;
    missed: (id: string) => void;
    putOff: (id: string) => void;
    cancel: (id: string) => void;
    stopAll: () => Promise<void>;
    /** Live: ring me about this promise now. Resolves to null, or the reason it can't. */
    callNow: (id: string) => Promise<string | null>;
  };
}

export const WorkspaceContext = createContext<Workspace | null>(null);

export function useWorkspace(): Workspace {
  const value = use(WorkspaceContext);
  if (!value) throw new Error('useWorkspace needs a WorkspaceProvider above it');
  return value;
}
