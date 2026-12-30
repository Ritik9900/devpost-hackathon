/** Shared types. Nothing in `domain/` may import React, the browser or a service. */

export type Party = 'you' | 'company' | 'witness';

export type ScenarioId = 'refund' | 'repair' | 'delivery' | 'claim' | 'ride' | 'appointment';

/** How the simulated representative behaves. */
export type Twist = 'wrong-reference' | 'no-date' | 'hedged' | 'objects';

/** `waiting` stays until the user reports a result. */
export type Outcome = 'waiting' | 'kept' | 'partial' | 'broken';

/** off: not on the call. waiting: joined, not introduced, so it may not take notes. */
export type WitnessState = 'off' | 'waiting' | 'listening' | 'left';

export interface DueDate {
  /** ISO 8601, UTC. */
  at: string;
  /** False when only a day was given, such as "by Friday". */
  hasTime: boolean;
}

/** What the witness has written down during a call. */
export interface Notes {
  what: string;
  due: DueDate | null;
  need: string;
  reference: string;
  /** Set when the reference was corrected, so the old value can be shown crossed out. */
  previousReference: string | null;
  /** True when the company said "should" rather than "will". */
  hedged: boolean;
}

export interface CaptionLine {
  id: number;
  /** null for an event, such as someone joining. */
  who: Party | null;
  text: string;
  /** The part of `text` that the witness noted. */
  highlight?: string;
}

export interface HistoryEntry {
  /** ISO 8601, UTC. */
  at: string;
  hasTime: boolean;
  text: string;
}

export interface PromiseRecord {
  id: string;
  scenarioId: ScenarioId;
  company: string;
  notes: Notes;
  status: Outcome;
  /** What the user reported, in the app's words. */
  told: string | null;
  /** When the witness would really check. */
  checkAt: string | null;
  /** When this test rings the browser. null when nothing is scheduled. */
  ringAt: string | null;
  missedCall: boolean;
  calledAt: string;
  createdAt: string;
  history: HistoryEntry[];
}
