/**
 * What people type to the witness or the company. The word lists match
 * `backend/app/domain/commands.py` and `objection.py`, so keep them in step.
 */
import { addDays, atHour, endOfDay, nextWeekday, spokenDay, spokenDigits } from './dates';
import type { Notes } from './types';

export type SpokenCommand = 'introduce' | 'recap' | 'add' | 'correct' | 'leave';

const DIGIT_WORDS: Record<string, string> = {
  zero: '0', oh: '0', one: '1', two: '2', three: '3', four: '4',
  five: '5', six: '6', seven: '7', eight: '8', nine: '9',
};

const INTRODUCE = ['introduce yourself', 'introduce', 'say hello'];
const LEAVE = ['leave', 'goodbye', 'good bye', 'bye', 'hang up'];
const CORRECT = ["that's wrong", 'that is wrong', 'wrong'];

const OBJECTIONS = [
  'i object', "i don't consent", 'i do not consent', "don't consent", 'no consent',
  'not comfortable with', "don't want an ai", "don't want the ai", 'do not want an ai', 'no ai',
  'remove the ai', 'take the ai off', 'get the ai off', 'ai to leave', 'ai should leave',
  'leave the call', 'leave this call', 'leave the line', 'you need to leave', 'you have to leave',
  'get off the call', 'get off this call', 'stop recording', "don't record", 'do not record',
  'not allowed to record', "can't have a third party", 'cannot have a third party',
  'no third parties',
];

function words(text: string): string[] {
  return text.toLowerCase().replace(/’/g, "'").match(/[a-z0-9']+/g) ?? [];
}

function contains(spoken: string[], phrase: string): boolean {
  return ` ${spoken.join(' ')} `.includes(` ${phrase} `);
}

export function isObjection(text: string): boolean {
  const spoken = words(text);
  return OBJECTIONS.some((phrase) => contains(spoken, phrase));
}

/** Anything that is not recognised counts as a request for a recap (AGENTS.md 4.3). */
export function parseCommand(text: string): SpokenCommand {
  const spoken = words(text);
  if (INTRODUCE.some((phrase) => contains(spoken, phrase))) return 'introduce';
  if (LEAVE.some((phrase) => contains(spoken, phrase))) return 'leave';
  if (spoken[0] === 'add' || spoken[0] === 'note') return 'add';
  if (spoken[0] === 'change' || spoken[0] === 'no') return 'correct';
  if (CORRECT.some((phrase) => contains(spoken, phrase))) return 'correct';
  return 'recap';
}

/** Finds "4792", "47 92" or "four seven nine two". Longer runs could be a card number. */
function findReference(text: string): string | null {
  const spoken = words(text).map((word) => DIGIT_WORDS[word] ?? word);
  const runs = spoken.map((word) => (/^\d+$/.test(word) ? word : ' ')).join('').split(' ');
  const longest = runs.sort((a, b) => b.length - a.length)[0] ?? '';
  return longest.length >= 2 && longest.length <= 12 ? longest : null;
}

export interface Edit {
  notes: Notes;
  reply: string;
}

const UNCLEAR = 'I’m not sure what to change. Is it the date or the reference?';

/** Changes exactly one field and reads back only that change. */
export function correctNotes(text: string, notes: Notes, now: Date): Edit {
  const reference = findReference(text);
  if (reference) {
    return {
      notes: { ...notes, reference, previousReference: notes.reference },
      reply: `Changed. The reference is ${spokenDigits(reference)}.`,
    };
  }
  const spoken = words(text);
  const day = spoken.includes('tomorrow')
    ? addDays(now, 1)
    : spoken.map((word) => nextWeekday(word, now)).find((date) => date !== null);
  if (day) {
    const hasTime = notes.due?.hasTime ?? false;
    const at = notes.due && hasTime ? atHour(day, new Date(notes.due.at).getHours()) : endOfDay(day);
    return {
      notes: { ...notes, due: { at: at.toISOString(), hasTime } },
      reply: `Changed. The due date is ${spokenDay(day)}.`,
    };
  }
  return { notes, reply: UNCLEAR };
}

/** "note that I need to send photos" becomes "Send photos". */
export function addToNotes(text: string, notes: Notes): Edit {
  const task = text
    .trim()
    .replace(/^(add|note)( that)?\s*/i, '')
    .replace(/^(i|we) (need|have) to\s+/i, '')
    .replace(/[.!?]+$/, '')
    .slice(0, 120);
  if (!task) return { notes, reply: 'What would you like me to add?' };
  const need = task.charAt(0).toUpperCase() + task.slice(1);
  return { notes: { ...notes, need }, reply: `Added. ${need}.` };
}

/** The representative answers ordinary talk without ever making a promise. */
export function companyReply(text: string): string {
  const asks = /\?\s*$/.test(text) || /^(can|could|would|will|when|what|who|how|why|is|are|do)\b/i.test(text.trim());
  return asks ? 'We can look into it.' : 'I see. Is there anything else?';
}
