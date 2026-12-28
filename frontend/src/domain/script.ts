/**
 * Every line of a simulated call, built from a scenario, a twist and today's date.
 * Pure functions: the timing and the voices live in `services/scriptedCall.ts`.
 */
import { addWorkingDays, atHour, dayWord, endOfDay, formatDay, spokenDay, spokenDigits, spokenDue } from './dates';
import type { Scenario } from './scenarios';
import type { DueDate, Notes, Party, PromiseRecord, Twist, WitnessState } from './types';

export type Beat = 'open' | 'add' | 'introduce' | 'recap' | 'object' | 'leave';
export type NextStep = Exclude<Beat, 'open' | 'object' | 'leave'> | 'end';

export interface ScriptChange {
  witness?: WitnessState;
  notes?: Notes | null;
  readBack?: boolean;
  /** The company has already made its one correction. */
  corrected?: boolean;
}

export interface ScriptLine {
  who: Party | null;
  text: string;
  highlight?: string;
  /** Applied once the line has been spoken. */
  then?: ScriptChange;
}

export interface ScriptBeat {
  lines: ScriptLine[];
  next: NextStep;
}

export interface ScriptContext {
  scenario: Scenario;
  twist: Twist;
  now: Date;
  wakePhrase: string;
  notes: Notes | null;
  corrected: boolean;
  /** Set when calling back about an earlier promise. */
  previous: PromiseRecord | null;
}

export const ANNOUNCEMENT =
  'Hello. I’m an AI that turns speech into notes about promises. I don’t keep audio. If you’d like me to leave, just say so.';
export const GOODBYE = 'Of course. I’m leaving now, and my notes are deleted.';
export const NOTHING_HEARD = 'I haven’t heard a specific promise yet.';
export const TIME_LIMIT = 'I’ve reached my time limit, so I’m leaving the call now.';

export function capitalise(text: string): string {
  return text.replace(/[a-z]/i, (letter) => letter.toUpperCase());
}

/** "[Wake phrase], what did you get?" */
export function withWakePhrase(wakePhrase: string, words: string): string {
  return `${capitalise(wakePhrase)}, ${words}`;
}

function dueDate(scenario: Scenario, now: Date): { due: DueDate; day: string } {
  const { workingDays, hour } = scenario.due;
  const day = addWorkingDays(now, workingDays);
  const at = hour === null ? endOfDay(day) : atHour(day, hour);
  return { due: { at: at.toISOString(), hasTime: hour !== null }, day: dayWord(day, now) };
}

export function recapText(scenario: Scenario, notes: Notes, now: Date): string {
  const parts = [`I heard ${scenario.spokenWhat}${notes.due ? `, by ${spokenDue(notes.due)}` : ''}.`];
  if (notes.hedged) parts.push('They said “should”, so it isn’t certain.');
  if (scenario.spokenNeed && notes.need === scenario.need(formatDay(now))) {
    parts.push(scenario.spokenNeed);
  } else if (notes.need !== 'Nothing') {
    parts.push(`You need to ${notes.need.charAt(0).toLowerCase()}${notes.need.slice(1)}.`);
  }
  parts.push(`Reference ${spokenDigits(notes.reference)}.`);
  if (!notes.due) parts.push('When will that happen?');
  return parts.join(' ');
}

const objection: ScriptLine[] = [
  { who: 'company', text: 'Actually, I’d rather not have an AI on this call.' },
  { who: 'witness', text: GOODBYE, then: { witness: 'left', notes: null } },
  { who: null, text: 'The witness hung up. You and the company are still connected.' },
];

function open({ scenario, previous }: ScriptContext): ScriptBeat {
  const problem = previous
    ? `I’m calling back about ${scenario.referenceName} ${previous.notes.reference}. ${previous.told ?? 'I’m still waiting'}.`
    : scenario.problem;
  return {
    lines: [
      { who: 'company', text: scenario.greeting },
      { who: 'you', text: problem },
      { who: 'you', text: 'Before we go on, can I add an AI to note what’s promised?' },
      { who: 'company', text: 'Sure, go ahead.' },
    ],
    next: 'add',
  };
}

function add({ wakePhrase }: ScriptContext): ScriptBeat {
  return {
    lines: [
      { who: null, text: 'The witness joined the call.', then: { witness: 'waiting' } },
      { who: 'witness', text: `I’m ready. Say “${wakePhrase}, introduce yourself.”` },
    ],
    next: 'introduce',
  };
}

function introduce(context: ScriptContext): ScriptBeat {
  const { scenario, twist, now, wakePhrase, previous } = context;
  const { due, day } = dueDate(scenario, now);
  const undated = twist === 'no-date';
  const reference = twist === 'wrong-reference' ? scenario.reference.wrong : scenario.reference.right;
  const words = undated
    ? scenario.promiseWithoutDate
    : twist === 'hedged'
      ? scenario.promiseHedged(day)
      : scenario.promise(day);
  const promise = `${words} Your ${scenario.referenceName} is ${reference}.`;
  const need = scenario.need(formatDay(now));
  const notes: Notes = {
    what: scenario.what,
    due: undated ? null : due,
    need: undated ? (scenario.needWithoutDate ?? need) : need,
    reference,
    previousReference: null,
    hedged: twist === 'hedged',
  };
  const lines: ScriptLine[] = [
    { who: 'you', text: withWakePhrase(wakePhrase, 'introduce yourself.') },
    { who: 'witness', text: ANNOUNCEMENT, then: { witness: 'listening' } },
    { who: 'you', text: previous ? 'What will you do about it, and when?' : scenario.question },
    {
      who: 'company',
      text: previous ? `I’m sorry about that. ${promise}` : promise,
      highlight: promise,
      then: { notes },
    },
  ];
  return twist === 'objects'
    ? { lines: [...lines, ...objection], next: 'end' }
    : { lines, next: 'recap' };
}

function recap(context: ScriptContext): ScriptBeat {
  const { scenario, twist, now, wakePhrase, notes, corrected } = context;
  const ask: ScriptLine = { who: 'you', text: withWakePhrase(wakePhrase, 'what did you get?') };
  if (!notes) return { lines: [ask, { who: 'witness', text: NOTHING_HEARD }], next: 'end' };

  const lines: ScriptLine[] = [
    ask,
    { who: 'witness', text: recapText(scenario, notes, now), then: { readBack: true } },
  ];
  if (twist === 'wrong-reference' && !corrected && notes.reference === scenario.reference.wrong) {
    const right = scenario.reference.right;
    const spoken = `It’s ${spokenDigits(right)}.`;
    lines.push(
      { who: 'company', text: `Sorry, I read that out wrong. ${spoken}`, highlight: spoken },
      {
        who: 'witness',
        text: `Changed. The reference is ${spokenDigits(right)}.`,
        then: {
          corrected: true,
          notes: { ...notes, reference: right, previousReference: notes.reference },
        },
      },
    );
  }
  if (!notes.due) {
    const { due, day } = dueDate(scenario, now);
    const answer = capitalise(scenario.dateAnswer(day));
    lines.push(
      { who: 'company', text: answer, highlight: answer },
      {
        who: 'witness',
        text: `Changed. The due date is ${spokenDay(new Date(due.at))}.`,
        then: { corrected: true, notes: { ...notes, due } },
      },
    );
  }
  return { lines, next: 'end' };
}

export function buildBeat(beat: Beat, context: ScriptContext): ScriptBeat {
  switch (beat) {
    case 'open':
      return open(context);
    case 'add':
      return add(context);
    case 'introduce':
      return introduce(context);
    case 'recap':
      return recap(context);
    case 'object':
      return { lines: objection, next: 'end' };
    case 'leave':
      return {
        lines: [
          { who: 'you', text: withWakePhrase(context.wakePhrase, 'leave.') },
          { who: 'witness', text: GOODBYE, then: { witness: 'left', notes: null } },
          { who: null, text: 'The witness hung up. You and the company are still connected.' },
        ],
        next: 'end',
      };
  }
}
