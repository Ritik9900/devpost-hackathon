import { describe, expect, it } from 'vitest';
import {
  addWorkingDays, atHour, checkTime, dayWord, endOfDay, formatDue, formatTime, nextWeekday,
  spokenDigits, spokenDue,
} from './dates';

const wednesday = new Date(2027, 0, 6, 15, 30);
const friday = new Date(2027, 0, 8);

describe('dates', () => {
  it('skips weekends when counting working days', () => {
    expect(addWorkingDays(wednesday, 2).getDate()).toBe(8);
    expect(addWorkingDays(friday, 1).getDate()).toBe(11);
  });

  it('says tomorrow only for the next day', () => {
    expect(dayWord(new Date(2027, 0, 7, 1), wednesday)).toBe('tomorrow');
    expect(dayWord(friday, wednesday)).toBe('Friday');
  });

  it('writes and speaks a due date in full', () => {
    const noon = { at: atHour(friday, 12).toISOString(), hasTime: true };
    const day = { at: endOfDay(friday).toISOString(), hasTime: false };
    expect(formatDue(noon)).toBe('Friday 8 January, noon');
    expect(formatDue(day)).toBe('Friday 8 January');
    expect(formatDue(null)).toBe('Not given yet');
    expect(spokenDue(noon)).toBe('noon on Friday the eighth of January');
    expect(spokenDue(day)).toBe('Friday the eighth of January');
  });

  it('formats times', () => {
    expect(formatTime(new Date(2027, 0, 1, 0, 0))).toBe('12 am');
    expect(formatTime(new Date(2027, 0, 1, 13, 5))).toBe('1.05 pm');
  });

  it('checks an hour after a stated time, or the next morning after a day', () => {
    const afterNoon = checkTime({ at: atHour(friday, 12).toISOString(), hasTime: true });
    expect([afterNoon.getDate(), afterNoon.getHours()]).toEqual([8, 13]);
    const nextMorning = checkTime({ at: endOfDay(friday).toISOString(), hasTime: false });
    expect([nextMorning.getDate(), nextMorning.getHours()]).toEqual([9, 10]);
  });

  it('finds the next weekday, never today', () => {
    expect(nextWeekday('wednesday', wednesday)?.getDate()).toBe(13);
    expect(nextWeekday('Friday', wednesday)?.getDate()).toBe(8);
    expect(nextWeekday('someday', wednesday)).toBeNull();
  });

  it('reads references digit by digit', () => {
    expect(spokenDigits('4792')).toBe('four, seven, nine, two');
    expect(spokenDigits('4792', true)).toBe('four … seven … nine … two');
  });
});
