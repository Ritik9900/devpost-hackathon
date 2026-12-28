/** The follow-up conversation, as a small tree of steps. */
import { spokenDigits, spokenDue, weekday } from './dates';
import type { Answer, Scenario } from './scenarios';
import type { Outcome, Party, PromiseRecord } from './types';

export type StepId =
  | 'hello' | 'ask' | 'kept' | 'partial' | 'broken' | 'facts' | 'bye'
  | 'unsure' | 'later' | 'again' | 'wrong' | 'stop';

export interface FollowUpStep {
  lines: { who: Party; text: string }[];
  choices: { label: string; to: StepId }[];
  /** Details stay hidden until the user confirms who they are. */
  reveals?: true;
  result?: { status: Exclude<Outcome, 'waiting'>; told: string };
  /** again: ring later. off: no more calls to this user. */
  effect?: 'again' | 'off';
}

const CALL_BACK: FollowUpStep['choices'] = [
  { label: 'Tomorrow at 10 am', to: 'again' },
  { label: 'Don’t call back', to: 'stop' },
];
const DETAILS: FollowUpStep['choices'] = [
  { label: 'Yes, slowly', to: 'facts' },
  { label: 'No, thanks', to: 'bye' },
];

function factsText(promise: PromiseRecord, scenario: Scenario): string {
  const { notes } = promise;
  const due = notes.due ? `, by ${spokenDue(notes.due)}` : '';
  const day = weekday(new Date(promise.calledAt));
  return `On ${day}, I heard ${scenario.spokenWhat}${due}. The reference is ${spokenDigits(notes.reference, true)}.`;
}

export function followUpStep(id: StepId, promise: PromiseRecord, scenario: Scenario): FollowUpStep {
  const outcome = (status: Exclude<Outcome, 'waiting'>): FollowUpStep => {
    const answer: Answer = scenario.answers[status];
    return {
      lines: [
        { who: 'you', text: answer.said },
        { who: 'witness', text: answer.reply },
      ],
      choices: status === 'kept' ? [] : DETAILS,
      result: { status, told: answer.told },
    };
  };

  switch (id) {
    case 'hello':
      return {
        lines: [
          {
            who: 'witness',
            text: 'Hi, it’s your AI call witness. Am I speaking with the person who asked me to check on something? Is now a good time?',
          },
        ],
        choices: [
          { label: 'Yes, go ahead', to: 'ask' },
          { label: 'Not now', to: 'later' },
          { label: 'Wrong person', to: 'wrong' },
        ],
      };
    case 'ask':
      return {
        lines: [
          { who: 'you', text: 'Yes, go ahead.' },
          { who: 'witness', text: scenario.check },
        ],
        choices: [
          { label: scenario.answers.kept.label, to: 'kept' },
          { label: scenario.answers.partial.label, to: 'partial' },
          { label: scenario.answers.broken.label, to: 'broken' },
          { label: 'I haven’t checked', to: 'unsure' },
        ],
        reveals: true,
      };
    case 'kept':
    case 'partial':
    case 'broken':
      return outcome(id);
    case 'facts':
      return {
        lines: [
          { who: 'you', text: 'Yes, slowly.' },
          { who: 'witness', text: factsText(promise, scenario) },
        ],
        choices: [],
      };
    case 'bye':
      return {
        lines: [
          { who: 'you', text: 'No, thanks.' },
          { who: 'witness', text: 'Okay. The details stay in your promises. Goodbye.' },
        ],
        choices: [],
      };
    case 'unsure':
    case 'later':
      return {
        lines: [
          { who: 'you', text: id === 'unsure' ? 'I haven’t checked.' : 'Not now.' },
          { who: 'witness', text: 'No problem. When should I call back?' },
        ],
        choices: CALL_BACK,
      };
    case 'again':
      return {
        lines: [
          { who: 'you', text: 'Tomorrow at ten.' },
          { who: 'witness', text: 'I’ll call you tomorrow at ten. Goodbye.' },
        ],
        choices: [],
        effect: 'again',
      };
    case 'wrong':
      return {
        lines: [
          { who: 'you', text: 'You’ve got the wrong person.' },
          { who: 'witness', text: 'I’m sorry about that. I won’t call this number again.' },
        ],
        choices: [],
        effect: 'off',
      };
    case 'stop':
      return {
        lines: [
          { who: 'you', text: 'Stop calling me.' },
          { who: 'witness', text: 'Understood. I’ve cancelled all your follow-up calls.' },
        ],
        choices: [],
        effect: 'off',
      };
  }
}
