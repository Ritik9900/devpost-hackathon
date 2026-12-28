import { describe, expect, it } from 'vitest';
import { followUpStep, type StepId } from './followUp';
import { isFresh, promiseFromCall, putOff, withoutFollowUp, withResult } from './promises';
import { SCENARIO_LIST, SCENARIOS } from './scenarios';
import type { Notes } from './types';

const calledAt = new Date(2027, 0, 6, 15, 30);
const now = new Date(2027, 0, 6, 15, 35);
const notes: Notes = {
  what: 'Refund of $129 to your card',
  due: { at: new Date(2027, 0, 8, 23, 59).toISOString(), hasTime: false },
  need: 'Nothing',
  reference: '4792',
  previousReference: '4729',
  hedged: false,
};
const call = { id: 'one', scenario: SCENARIOS.refund, notes, readBack: true, calledAt, previous: null };
const rules = { allowed: true, delaySeconds: 60, now };
const promise = promiseFromCall(call, rules);

describe('promiseFromCall', () => {
  it('books the check for the next morning and rings the test in a minute', () => {
    expect(new Date(promise.checkAt!)).toEqual(new Date(2027, 0, 9, 10));
    expect(new Date(promise.ringAt!).getTime() - now.getTime()).toBe(60_000);
    expect(promise.history.map((entry) => entry.text)).toEqual([
      'I heard the promise and read it back.',
      'The reference changed from 4729 to 4792.',
    ]);
  });

  it('books nothing without permission or without a date', () => {
    expect(promiseFromCall(call, { ...rules, allowed: false }).ringAt).toBeNull();
    expect(promiseFromCall({ ...call, notes: { ...notes, due: null } }, rules).ringAt).toBeNull();
  });
});

describe('results', () => {
  it('records what the user said, and replaces it if they answer again', () => {
    const first = withResult(promise, 'partial', 'Only $89 arrived');
    expect(first.history.at(-1)!.text).toBe('I called you. You told me only $89 arrived.');
    const second = withResult(first, 'kept', 'The full $129 arrived');
    expect(second.status).toBe('kept');
    expect(second.history).toHaveLength(first.history.length);
  });

  it('puts a check off by one day', () => {
    const later = putOff(promise, now, 60);
    expect(new Date(later.checkAt!)).toEqual(new Date(2027, 0, 10, 10));
    expect(later.status).toBe('waiting');
  });

  it('cancels only what is still waiting', () => {
    expect(withoutFollowUp(promise)).toMatchObject({ ringAt: null, checkAt: null });
    const closed = withResult(promise, 'kept', 'The full $129 arrived');
    expect(withoutFollowUp(closed)).toBe(closed);
  });

  it('expires after a day', () => {
    expect(isFresh(promise, new Date(2027, 0, 7, 15, 34), 24)).toBe(true);
    expect(isFresh(promise, new Date(2027, 0, 7, 15, 36), 24)).toBe(false);
  });
});

describe('the follow-up conversation', () => {
  it.each(SCENARIO_LIST)('$id: every choice leads somewhere, and gives nothing away first', (scenario) => {
    const seen = new Set<StepId>();
    const visit = (id: StepId) => {
      if (seen.has(id)) return;
      seen.add(id);
      followUpStep(id, promise, scenario).choices.forEach(({ to }) => visit(to));
    };
    visit('hello');
    expect(seen.size).toBe(12);

    const opening = followUpStep('hello', promise, scenario).lines.map((line) => line.text).join(' ');
    expect(opening).not.toContain(scenario.company);
    expect(opening).not.toMatch(/\d/);
  });

  it('gives the corrected reference slowly', () => {
    const facts = followUpStep('facts', promise, SCENARIOS.refund).lines.at(-1)!.text;
    expect(facts).toBe(
      'On Wednesday, I heard a refund of 129 dollars to your card, by Friday the eighth of January. The reference is four … seven … nine … two.',
    );
  });
});
