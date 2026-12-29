/** Plays a simulated three-way call in the browser. Nothing is dialled or sent anywhere. */
import { config } from '../config';
import { addToNotes, companyReply, correctNotes, isObjection, parseCommand } from '../domain/commands';
import {
  buildBeat, GOODBYE, NOTHING_HEARD, TIME_LIMIT, withWakePhrase,
  type Beat, type NextStep, type ScriptChange, type ScriptLine,
} from '../domain/script';
import type { Scenario } from '../domain/scenarios';
import type { PromiseRecord, Twist } from '../domain/types';
import type { CallCommand, CallOptions, CallService, CallSession, CallState } from './calls';
import type { Speaker } from './speaker';
import { newId } from './storage';

const MINUTE = 60_000;

class ScriptedCall implements CallSession {
  readonly id = newId();
  readonly scripted = true;
  readonly calledAt = new Date();
  readonly scenario: Scenario;
  readonly previous: PromiseRecord | null;

  private readonly twist: Twist;
  private readonly speaker: Speaker;
  private readonly listeners = new Set<() => void>();
  private readonly timers: ReturnType<typeof setTimeout>[] = [];
  private corrected = false;
  private lineCount = 0;
  /** Goes up whenever something new starts, so an older exchange knows to stop. */
  private run = 0;
  private skipping = false;
  private state: CallState = {
    phase: 'live',
    lines: [],
    speaking: null,
    witness: 'off',
    notes: null,
    readBack: false,
    next: 'add',
    busy: false,
    online: true,
    nearlyOver: false,
  };

  constructor(options: CallOptions, speaker: Speaker) {
    this.scenario = options.scenario;
    this.twist = options.twist;
    this.previous = options.previous;
    this.speaker = speaker;
    this.speaker.setEnabled(options.sound);

    const limit = config.maxCallMinutes * MINUTE;
    this.timers.push(
      setTimeout(() => this.update({ nearlyOver: true }), limit - config.warnBeforeEndMinutes * MINUTE),
      setTimeout(() => void this.reachLimit(), limit),
    );
    window.addEventListener('online', this.watchConnection);
    window.addEventListener('offline', this.watchConnection);
    void this.playBeat('open');
  }

  getState = (): CallState => this.state;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  command(command: CallCommand): void {
    if (command === 'add' && this.state.witness !== 'off') return;
    if (command === 'introduce' && this.state.witness !== 'waiting') return;
    if (this.state.phase === 'live' && !this.state.busy) void this.playBeat(command);
  }

  say(text: string, to: 'company' | 'witness'): void {
    const words = text.trim();
    const { phase, busy, witness, next } = this.state;
    if (!words || phase !== 'live' || busy) return;

    if (to === 'company' || witness === 'off' || witness === 'left') {
      const present = witness === 'waiting' || witness === 'listening';
      const reply: ScriptLine =
        present && isObjection(words)
          ? { who: 'witness', text: GOODBYE, then: { witness: 'left', notes: null } }
          : { who: 'company', text: companyReply(words) };
      void this.play([{ who: 'you', text: words }, reply], reply.who === 'witness' ? 'end' : next);
      return;
    }
    void this.talkToWitness(words);
  }

  skip(): void {
    if (!this.state.busy) return;
    this.skipping = true;
    this.speaker.stop();
  }

  setSound(on: boolean): void {
    this.speaker.setEnabled(on);
  }

  hangUp(): void {
    if (this.state.phase === 'ended') return;
    this.run += 1;
    this.speaker.stop();
    this.timers.forEach(clearTimeout);
    window.removeEventListener('online', this.watchConnection);
    window.removeEventListener('offline', this.watchConnection);
    // The captions go with the call. Only the notes stay.
    this.update({ phase: 'ended', lines: [], speaking: null, busy: false, nearlyOver: false });
  }

  private watchConnection = (): void => this.update({ online: navigator.onLine });

  private async talkToWitness(words: string): Promise<void> {
    const { witness, notes, next } = this.state;
    const you: ScriptLine = { who: 'you', text: withWakePhrase(config.wakePhrase, words) };
    const command = parseCommand(words);

    if (command === 'leave' || isObjection(words)) return this.playBeat('leave', you);
    if (command === 'introduce' && witness === 'waiting') return this.playBeat('introduce');
    // Until it has introduced itself, the start command is the only thing it may act on.
    if (witness === 'waiting') return this.play([you], next);
    if (command === 'recap' || command === 'introduce') return this.playBeat('recap', you);
    if (!notes) return this.play([you, { who: 'witness', text: NOTHING_HEARD }], next);

    const edit = command === 'add' ? addToNotes(words, notes) : correctNotes(words, notes, new Date());
    return this.play([you, { who: 'witness', text: edit.reply, then: { notes: edit.notes } }], next);
  }

  private async reachLimit(): Promise<void> {
    if (this.state.witness === 'listening' || this.state.witness === 'waiting') {
      await this.play([{ who: 'witness', text: TIME_LIMIT }], 'end');
    }
    this.hangUp();
  }

  private playBeat(beat: Beat, opening?: ScriptLine): Promise<void> {
    const { lines, next } = buildBeat(beat, {
      scenario: this.scenario,
      twist: this.twist,
      now: this.calledAt,
      wakePhrase: config.wakePhrase,
      notes: this.state.notes,
      corrected: this.corrected,
      previous: this.previous,
    });
    return this.play(opening ? [opening, ...lines.slice(1)] : lines, next);
  }

  private async play(lines: ScriptLine[], next: NextStep): Promise<void> {
    this.run += 1;
    const run = this.run;
    this.skipping = false;
    this.update({ busy: true });

    for (const line of lines) {
      this.lineCount += 1;
      const { who, text, highlight } = line;
      this.update({
        lines: [...this.state.lines, { id: this.lineCount, who, text, ...(highlight && { highlight }) }],
        speaking: who,
      });
      if (who && !this.skipping) await this.speaker.say(text, who);
      if (run !== this.run) return;
      if (line.then) this.apply(line.then);
    }
    this.update({ busy: false, speaking: null, next });
  }

  private apply({ corrected, ...change }: ScriptChange): void {
    if (corrected) this.corrected = true;
    this.update(change);
  }

  private update(change: Partial<CallState>): void {
    this.state = { ...this.state, ...change };
    this.listeners.forEach((listener) => listener());
  }
}

export class ScriptedCalls implements CallService {
  readonly kind = 'scripted';
  private readonly speaker: Speaker;

  constructor(speaker: Speaker) {
    this.speaker = speaker;
  }

  start(options: CallOptions): CallSession {
    return new ScriptedCall(options, this.speaker);
  }
}
