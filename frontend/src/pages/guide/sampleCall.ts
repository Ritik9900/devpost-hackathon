/** A call frozen just after a correction, for the picture in the guide. */
import { config } from '../../config';
import { buildBeat, type Beat, type ScriptContext } from '../../domain/script';
import { SCENARIOS } from '../../domain/scenarios';
import type { CallState } from '../../services/calls';

export function sampleCall(now: Date): CallState {
  const context: ScriptContext = {
    scenario: SCENARIOS.refund,
    twist: 'wrong-reference',
    now,
    wakePhrase: config.wakePhrase,
    notes: null,
    corrected: false,
    previous: null,
  };
  const state: CallState = {
    phase: 'live',
    lines: [],
    speaking: 'witness',
    witness: 'off',
    notes: null,
    readBack: false,
    next: 'add',
    busy: false,
    online: true,
    nearlyOver: false,
  };
  const beats: Beat[] = ['open', 'add', 'introduce', 'recap'];
  for (const beat of beats) {
    const { lines, next } = buildBeat(beat, { ...context, notes: state.notes });
    for (const { who, text, highlight, then } of lines) {
      state.lines.push({ id: state.lines.length, who, text, ...(highlight && { highlight }) });
      if (then?.witness) state.witness = then.witness;
      if (then?.notes) state.notes = then.notes;
    }
    state.next = next;
  }
  return state;
}
