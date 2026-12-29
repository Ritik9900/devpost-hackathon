/**
 * What the screens need from a call. `ScriptedCalls` fakes it in the browser. A Twilio version
 * implements the same two interfaces, and no page has to change.
 */
import type { NextStep } from '../domain/script';
import type { Scenario } from '../domain/scenarios';
import type { CaptionLine, Notes, Party, PromiseRecord, Twist, WitnessState } from '../domain/types';

export type CallCommand = 'add' | 'introduce' | 'recap' | 'object' | 'leave';

export interface CallState {
  phase: 'live' | 'ended';
  /** Kept in memory for the length of the call and dropped when it ends. */
  lines: CaptionLine[];
  speaking: Party | null;
  witness: WitnessState;
  notes: Notes | null;
  readBack: boolean;
  /** The step that moves the call on. */
  next: NextStep;
  /** True while a scripted exchange is playing. */
  busy: boolean;
  online: boolean;
  nearlyOver: boolean;
}

export interface CallSession {
  readonly id: string;
  /** True when nobody is dialled. The call screen says so. */
  readonly scripted: boolean;
  readonly scenario: Scenario;
  readonly previous: PromiseRecord | null;
  readonly calledAt: Date;
  getState(): CallState;
  subscribe(listener: () => void): () => void;
  command(command: CallCommand): void;
  say(text: string, to: 'company' | 'witness'): void;
  /** Finishes the exchange that is playing. */
  skip(): void;
  setSound(on: boolean): void;
  hangUp(): void;
}

/** you: you speak through this browser. ai: a simulated caller speaks and you listen. */
export type CallMode = 'you' | 'ai';

export interface CallOptions {
  scenario: Scenario;
  twist: Twist;
  previous: PromiseRecord | null;
  sound: boolean;
  /** Live calls only. Scripted calls always play both sides. */
  mode?: CallMode;
}

export interface CallService {
  /** `scripted` calls dial nobody, and the screens say so. */
  readonly kind: 'scripted' | 'live';
  start(options: CallOptions): CallSession;
}
