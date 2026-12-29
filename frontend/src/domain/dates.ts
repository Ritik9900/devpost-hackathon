/**
 * Dates are worked out here, never by an AI. All values are local to the browser and are
 * stored as UTC ISO strings.
 */
import type { DueDate } from './types';

const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];
const ORDINALS = [
  '', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth',
  'eleventh', 'twelfth', 'thirteenth', 'fourteenth', 'fifteenth', 'sixteenth', 'seventeenth',
  'eighteenth', 'nineteenth', 'twentieth', 'twenty-first', 'twenty-second', 'twenty-third',
  'twenty-fourth', 'twenty-fifth', 'twenty-sixth', 'twenty-seventh', 'twenty-eighth',
  'twenty-ninth', 'thirtieth', 'thirty-first',
];
const DIGITS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'];

/** The hour a follow-up happens when the company gave a day but no time. */
const MORNING_CHECK_HOUR = 10;

export function addDays(from: Date, days: number): Date {
  const date = new Date(from);
  date.setDate(date.getDate() + days);
  return date;
}

export function addWorkingDays(from: Date, days: number): Date {
  let date = new Date(from);
  let left = days;
  while (left > 0) {
    date = addDays(date, 1);
    if (date.getDay() !== 0 && date.getDay() !== 6) left -= 1;
  }
  return date;
}

export function atHour(day: Date, hour: number): Date {
  const date = new Date(day);
  date.setHours(hour, 0, 0, 0);
  return date;
}

/** "Friday" as a due date means any time that day, so it is stored as the end of the day. */
export function endOfDay(day: Date): Date {
  const date = new Date(day);
  date.setHours(23, 59, 0, 0);
  return date;
}

export function weekday(date: Date): string {
  return DAYS[date.getDay()]!;
}

/** The next time this weekday comes round, or null if the word is not a weekday. */
export function nextWeekday(name: string, from: Date): Date | null {
  const target = DAYS.findIndex((day) => day.toLowerCase() === name.toLowerCase());
  if (target < 0) return null;
  const ahead = (target - from.getDay() + 7) % 7 || 7;
  return addDays(from, ahead);
}

/** Calendar days between two dates, ignoring the time and any clock change. */
export function daysBetween(from: Date, to: Date): number {
  const a = Date.UTC(from.getFullYear(), from.getMonth(), from.getDate());
  const b = Date.UTC(to.getFullYear(), to.getMonth(), to.getDate());
  return Math.round((b - a) / 86_400_000);
}

/** "tomorrow" or "Friday". Only safe for dates within the next week. */
export function dayWord(date: Date, now: Date): string {
  return daysBetween(now, date) === 1 ? 'tomorrow' : weekday(date);
}

/** Friday 8 January */
export function formatDay(date: Date): string {
  return `${weekday(date)} ${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

/** Fri 8 Jan */
export function formatShortDay(date: Date): string {
  return `${weekday(date).slice(0, 3)} ${date.getDate()} ${MONTHS[date.getMonth()]!.slice(0, 3)}`;
}

/** 10 am, noon, 1.30 pm */
export function formatTime(date: Date): string {
  const hours = date.getHours();
  const minutes = date.getMinutes();
  if (hours === 12 && minutes === 0) return 'noon';
  const clock = hours % 12 || 12;
  const tail = minutes ? `.${String(minutes).padStart(2, '0')}` : '';
  return `${clock}${tail} ${hours < 12 ? 'am' : 'pm'}`;
}

export function formatDue(due: DueDate | null): string {
  if (!due) return 'Not given yet';
  const date = new Date(due.at);
  return due.hasTime ? `${formatDay(date)}, ${formatTime(date)}` : formatDay(date);
}

/** Fri 8 Jan, 1 pm: for lists and tables, where the long form wraps. */
export function formatShortDue(due: DueDate): string {
  const date = new Date(due.at);
  return due.hasTime ? `${formatShortDay(date)}, ${formatTime(date)}` : formatShortDay(date);
}

/** Friday the eighth of January */
export function spokenDay(date: Date): string {
  return `${weekday(date)} the ${ORDINALS[date.getDate()]} of ${MONTHS[date.getMonth()]}`;
}

/** noon on Friday the eighth of January */
export function spokenDue(due: DueDate): string {
  const date = new Date(due.at);
  return due.hasTime ? `${formatTime(date)} on ${spokenDay(date)}` : spokenDay(date);
}

/** "four, seven, nine, two", or slowly: "four … seven … nine … two" */
export function spokenDigits(value: string, slowly = false): string {
  const digits = [...value].map((char) => (/\d/.test(char) ? DIGITS[Number(char)]! : char));
  return digits.join(slowly ? ' … ' : ', ');
}

/** One hour after a stated time. The next morning when only a day was given. */
export function checkTime(due: DueDate): Date {
  const date = new Date(due.at);
  if (due.hasTime) return new Date(date.getTime() + 3_600_000);
  return atHour(addDays(date, 1), MORNING_CHECK_HOUR);
}
