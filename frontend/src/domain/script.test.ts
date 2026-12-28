import { describe, expect, it } from 'vitest';
import { buildBeat, GOODBYE, type Beat, type ScriptContext, type ScriptLine } from './script';
import { SCENARIO_LIST, TWISTS } from './scenarios';
import type { Notes, Twist, WitnessState } from './types';

const now = new Date(2027, 0, 6, 15, 30);

function play(scenario: (typeof SCENARIO_LIST)[number], twist: Twist, beats: Beat[]) {
  const context: ScriptContext = {
    scenario, twist, now, wakePhrase: '[wake phrase]', notes: null, corrected: false, previous: null,
  };
  const lines: ScriptLine[] = [];
  let witness: WitnessState = 'off';
  let notes: Notes | null = null;
  const snapshots: (Notes | null)[] = [];
  for (const beat of beats) {
    const built = buildBeat(beat, { ...context, notes });
    for (const line of built.lines) {
      lines.push(line);
      if (line.then?.witness) witness = line.then.witness;
      if (line.then?.notes !== undefined) {
        notes = line.then.notes;
        snapshots.push(notes);
      }
    }
  }
  return { lines, witness, notes: notes as Notes | null, snapshots, said: lines.map((line) => line.text).join('\n') };
}

const all = SCENARIO_LIST.flatMap((scenario) => TWISTS.map(({ id }) => ({ name: `${scenario.id}, ${id}`, scenario, twist: id })));

describe.each(all)('$name', ({ scenario, twist }) => {
  const heard = play(scenario, twist, ['open', 'add', 'introduce']);

  it('notes nothing before the introduction is over', () => {
    const introduced = heard.lines.findIndex((line) => line.then?.witness === 'listening');
    const noted = heard.lines.findIndex((line) => line.then?.notes);
    expect(introduced).toBeGreaterThan(0);
    expect(noted).toBeGreaterThan(introduced);
  });

  it('keeps only facts that were said', () => {
    const [first] = heard.snapshots;
    const promise = heard.lines.find((line) => line.then?.notes)!;
    expect(promise.text).toContain(first!.reference);
    expect(first!.hedged).toBe(promise.text.includes('should'));
  });
});

describe('each twist', () => {
  const refund = SCENARIO_LIST[0]!;

  it('corrects one field and reads back only the change', () => {
    const { snapshots, lines } = play(refund, 'wrong-reference', ['open', 'add', 'introduce', 'recap']);
    expect(snapshots).toHaveLength(2);
    expect(snapshots[1]).toEqual({ ...snapshots[0], reference: '4792', previousReference: '4729' });
    expect(lines.at(-1)!.text).toBe('Changed. The reference is four, seven, nine, two.');
  });

  it('asks for a missing date once, then fills it in', () => {
    const { snapshots, said } = play(refund, 'no-date', ['open', 'add', 'introduce', 'recap', 'recap']);
    expect(snapshots[0]!.due).toBeNull();
    expect(snapshots[1]!.due).not.toBeNull();
    expect(said.match(/When will that happen\?/g)).toHaveLength(1);
  });

  it('keeps the doubt in a hedged promise', () => {
    const { said } = play(refund, 'hedged', ['open', 'add', 'introduce', 'recap']);
    expect(said).toContain('They said “should”, so it isn’t certain.');
  });

  it('deletes the notes and leaves when the company objects', () => {
    const { notes, witness, said } = play(refund, 'objects', ['open', 'add', 'introduce']);
    expect(notes).toBeNull();
    expect(witness).toBe('left');
    expect(said).toContain(GOODBYE);
  });
});
