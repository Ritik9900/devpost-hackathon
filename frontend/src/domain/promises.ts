/** Turning a call into a saved promise, and updating it as things happen. */
import { addDays, atHour, checkTime } from './dates';
import type { Scenario } from './scenarios';
import type { HistoryEntry, Notes, Outcome, PromiseRecord } from './types';

interface FinishedCall {
  id: string;
  scenario: Scenario;
  notes: Notes;
  readBack: boolean;
  calledAt: Date;
  previous: PromiseRecord | null;
}

interface FollowUpRules {
  allowed: boolean;
  delaySeconds: number;
  now: Date;
}

export function promiseFromCall(call: FinishedCall, rules: FollowUpRules): PromiseRecord {
  const { notes, scenario, calledAt } = call;
  const at = calledAt.toISOString();
  const history: HistoryEntry[] = [
    {
      at,
      hasTime: false,
      text: `${call.previous ? 'You called again. ' : ''}I heard the promise${call.readBack ? ' and read it back' : ''}.`,
    },
  ];
  if (notes.previousReference) {
    history.push({
      at,
      hasTime: false,
      text: `The reference changed from ${notes.previousReference} to ${notes.reference}.`,
    });
  }
  const willCheck = rules.allowed && notes.due !== null;
  return {
    id: call.id,
    scenarioId: scenario.id,
    company: scenario.company,
    notes,
    status: 'waiting',
    told: null,
    checkAt: willCheck && notes.due ? checkTime(notes.due).toISOString() : null,
    ringAt: willCheck ? inSeconds(rules.now, rules.delaySeconds) : null,
    missedCall: false,
    calledAt: at,
    createdAt: rules.now.toISOString(),
    history,
  };
}

export function inSeconds(now: Date, seconds: number): string {
  return new Date(now.getTime() + seconds * 1000).toISOString();
}

export function withResult(
  promise: PromiseRecord,
  status: Exclude<Outcome, 'waiting'>,
  told: string,
): PromiseRecord {
  const said = told.charAt(0).toLowerCase() + told.slice(1);
  const at = promise.checkAt ?? promise.createdAt;
  return {
    ...promise,
    status,
    told,
    ringAt: null,
    missedCall: false,
    history: [
      // Answering the same follow-up again replaces the first answer.
      ...promise.history.filter((entry) => !(entry.hasTime && entry.at === at)),
      { at, hasTime: true, text: `I called you. You told me ${said}.` },
    ],
  };
}

/** "Tomorrow at 10 am", counted from the day of the follow-up that was put off. */
export function putOff(promise: PromiseRecord, now: Date, delaySeconds: number): PromiseRecord {
  const checked = new Date(promise.checkAt ?? now);
  return {
    ...promise,
    status: 'waiting',
    told: null,
    checkAt: atHour(addDays(checked, 1), 10).toISOString(),
    ringAt: inSeconds(now, delaySeconds),
    missedCall: false,
    history: [
      ...promise.history.filter((entry) => !(entry.hasTime && entry.at === checked.toISOString())),
      { at: checked.toISOString(), hasTime: true, text: 'I called you. You asked me to try the next day.' },
    ],
  };
}

export function withoutFollowUp(promise: PromiseRecord): PromiseRecord {
  return promise.status === 'waiting'
    ? { ...promise, checkAt: null, ringAt: null, missedCall: false }
    : promise;
}

export function isFresh(promise: PromiseRecord, now: Date, hours: number): boolean {
  return now.getTime() - new Date(promise.createdAt).getTime() < hours * 3_600_000;
}
