/**
 * A real test call. The backend joins three Twilio lines into a conference: this browser (or a
 * simulated caller), a fictional company voiced by Gemini, and the real witness. This class turns
 * the backend's live events into the same `CallState` the call screen draws for scripted calls.
 */
import type { Call } from '@twilio/voice-sdk';
import type { NextStep } from '../domain/script';
import type { Scenario } from '../domain/scenarios';
import type { CaptionLine, Notes, Party, PromiseRecord, Twist, WitnessState } from '../domain/types';
import { ApiError, listen, request, type ServerEvent } from './api';
import type { CallCommand, CallMode, CallOptions, CallService, CallSession, CallState } from './calls';
import type { VoicePhone } from './voicePhone';

const PROBLEMS: Record<string, string> = {
  busy: 'Another test call is running. Try again in a few minutes.',
  daily_limit: 'Today’s test calls are used up for everyone. Try again tomorrow.',
  account_limit: 'You’ve used today’s test calls. Try again tomorrow.',
  not_configured: 'Test calls aren’t set up on this server yet.',
  witness_absent: 'The witness isn’t on the call yet.',
  offline: 'You’re offline, so the call couldn’t start.',
};

const LEGS: Record<string, string> = {
  company: 'the company',
  customer: 'the simulated caller',
  witness: 'the witness',
  browser: 'this browser',
};

export function nextStep(witness: WitnessState): NextStep {
  return { off: 'add', waiting: 'introduce', listening: 'recap', left: 'end' }[witness] as NextStep;
}

/** A random UUID, also on plain http where crypto.randomUUID is missing. */
export function uuid(): string {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = ((bytes[6] ?? 0) & 0x0f) | 0x40; // version 4
  bytes[8] = ((bytes[8] ?? 0) & 0x3f) | 0x80; // RFC 4122 variant
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function isParty(value: unknown): value is Party {
  return value === 'you' || value === 'company' || value === 'witness';
}

function isWitnessState(value: unknown): value is WitnessState {
  return value === 'off' || value === 'waiting' || value === 'listening' || value === 'left';
}

export class LiveCall implements CallSession {
  readonly id = uuid();
  readonly scripted = false;
  readonly calledAt = new Date();
  readonly scenario: Scenario;
  readonly previous: PromiseRecord | null;
  readonly mode: CallMode;

  private readonly twist: Twist;
  private readonly phone: VoicePhone;
  private readonly listeners = new Set<() => void>();
  private stopEvents: (() => void) | null = null;
  private line: Call | null = null;
  private muted = false;
  private sound: boolean;
  private lineCount = 0;
  private speakingTimer: ReturnType<typeof setTimeout> | null = null;
  private state: CallState = {
    phase: 'live',
    lines: [],
    speaking: null,
    witness: 'off',
    notes: null,
    readBack: false,
    next: 'add',
    busy: true,
    online: navigator.onLine,
    nearlyOver: false,
  };
  /** When the witness will ring back, once the backend has scheduled it. */
  followUpAt: string | null = null;

  constructor(options: CallOptions, phone: VoicePhone) {
    this.scenario = options.scenario;
    this.twist = options.twist;
    this.previous = options.previous;
    this.mode = options.mode ?? 'you';
    this.sound = options.sound;
    this.phone = phone;
    window.addEventListener('online', this.watchConnection);
    window.addEventListener('offline', this.watchConnection);
    void this.begin();
  }

  getState = (): CallState => this.state;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  command(command: CallCommand): void {
    if (this.state.phase !== 'live' || this.state.busy) return;
    this.update({ busy: true });
    request<void>(`/calls/${this.id}/command`, { method: 'POST', body: { command } })
      .catch((error: unknown) => this.problem(error))
      .finally(() => this.update({ busy: false }));
  }

  say(text: string, to: 'company' | 'witness'): void {
    const words = text.trim();
    if (!words || this.state.phase !== 'live') return;
    request<void>(`/calls/${this.id}/say`, { method: 'POST', body: { text: words, to } }).catch(
      (error: unknown) => this.problem(error),
    );
  }

  /** Live speech cannot be skipped. */
  skip(): void {}

  setSound(on: boolean): void {
    this.sound = on;
    if (this.mode === 'ai') {
      if (on) void this.joinLine({ callId: this.id, listen: '1' });
      else this.dropLine();
    }
  }

  setMuted(muted: boolean): void {
    this.muted = muted;
    this.line?.mute(muted);
  }

  hangUp(): void {
    if (this.state.phase === 'ended') return;
    void request<void>(`/calls/${this.id}/end`, { method: 'POST' }).catch(() => undefined);
    this.finish();
  }

  private async begin(): Promise<void> {
    try {
      await request<{ id: string }>('/calls', {
        method: 'POST',
        body: {
          id: this.id,
          scenario: this.scenario.id,
          twist: this.twist,
          mode: this.mode,
          ...(this.previous ? { previousReference: this.previous.notes.reference } : {}),
        },
      });
    } catch (error) {
      this.problem(error);
      this.finish({ keepLines: true });
      return;
    }
    this.stopEvents = listen(`/calls/${this.id}/events`, (event) => this.handle(event));
    this.update({ busy: false });
    if (this.mode === 'you') await this.joinLine({ callId: this.id });
    else if (this.sound) await this.joinLine({ callId: this.id, listen: '1' });
  }

  private async joinLine(params: Record<string, string>): Promise<void> {
    if (this.line || this.state.phase !== 'live') return;
    try {
      const line = await this.phone.connect(params);
      if (this.state.phase !== 'live') {
        line.disconnect();
        return;
      }
      this.line = line;
      if (this.muted) line.mute(true);
      line.on('disconnect', () => {
        this.line = null;
        // Your own line going down ends a call you were speaking on.
        if (this.mode === 'you') this.hangUp();
      });
    } catch {
      this.addLine(null, 'This browser couldn’t join the call. Check the microphone permission.');
      if (this.mode === 'you') this.hangUp();
    }
  }

  private dropLine(): void {
    const line = this.line;
    this.line = null;
    line?.disconnect();
  }

  private handle(event: ServerEvent): void {
    switch (event.type) {
      case 'caption':
        this.addLine(isParty(event.who) ? event.who : null, String(event.text ?? ''));
        break;
      case 'witness':
        if (isWitnessState(event.state)) this.update({ witness: event.state, next: nextStep(event.state) });
        break;
      case 'notes':
        this.update({ notes: (event.notes as Notes | null) ?? null });
        break;
      case 'readBack':
        this.update({ readBack: true });
        break;
      case 'leg':
        if (event.status === 'joined' && typeof event.leg === 'string' && event.leg !== 'browser') {
          this.addLine(null, `${capitalise(LEGS[event.leg] ?? event.leg)} joined the call.`);
        }
        break;
      case 'problem':
        this.addLine(null, `Twilio couldn’t dial ${LEGS[String(event.leg)] ?? 'a line'}.`);
        break;
      case 'nearlyOver':
        this.update({ nearlyOver: true });
        break;
      case 'followUp':
        this.followUpAt = typeof event.at === 'string' ? event.at : null;
        this.notify();
        break;
      case 'ended':
        this.finish();
        break;
    }
  }

  private addLine(who: Party | null, text: string): void {
    if (!text) return;
    this.lineCount += 1;
    const line: CaptionLine = { id: this.lineCount, who, text };
    this.update({ lines: [...this.state.lines, line], speaking: who });
    if (this.speakingTimer) clearTimeout(this.speakingTimer);
    const words = text.split(/\s+/).length;
    this.speakingTimer = setTimeout(() => this.update({ speaking: null }), Math.max(1500, words * 400));
  }

  private problem(error: unknown): void {
    const code = error instanceof ApiError ? error.code : 'unavailable';
    this.addLine(null, PROBLEMS[code] ?? 'Something went wrong. Please try again.');
  }

  private finish({ keepLines = false } = {}): void {
    if (this.state.phase === 'ended') return;
    this.stopEvents?.();
    this.stopEvents = null;
    this.dropLine();
    if (this.speakingTimer) clearTimeout(this.speakingTimer);
    window.removeEventListener('online', this.watchConnection);
    window.removeEventListener('offline', this.watchConnection);
    // The captions go with the call, unless they explain why it never started.
    this.update({ phase: 'ended', lines: keepLines ? this.state.lines : [], speaking: null, busy: false });
  }

  private watchConnection = (): void => this.update({ online: navigator.onLine });

  private update(change: Partial<CallState>): void {
    this.state = { ...this.state, ...change };
    this.notify();
  }

  private notify(): void {
    this.listeners.forEach((listener) => listener());
  }
}

function capitalise(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export class LiveCalls implements CallService {
  readonly kind = 'live';
  private readonly phone: VoicePhone;

  constructor(phone: VoicePhone) {
    this.phone = phone;
  }

  start(options: CallOptions): CallSession {
    return new LiveCall(options, this.phone);
  }
}

