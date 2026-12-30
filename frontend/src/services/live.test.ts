import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SCENARIOS } from '../domain/scenarios';
import { ApiError, request } from './api';
import { LiveCall, nextStep } from './liveCall';
import { fetchPromises } from './serverData';
import { ServerAuth } from './serverAuth';
import type { VoicePhone } from './voicePhone';

class FakeEventSource {
  static last: FakeEventSource | null = null;
  readonly url: string;
  onmessage: ((message: { data: string }) => void) | null = null;
  closed = false;

  constructor(url: string) {
    this.url = url;
    FakeEventSource.last = this;
  }

  emit(event: object) {
    this.onmessage?.({ data: JSON.stringify(event) });
  }

  close() {
    this.closed = true;
  }
}

function reply(status: number, body?: unknown) {
  return Promise.resolve(
    new Response(body === undefined ? null : JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    }),
  );
}

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  fetchMock = vi.fn(() => reply(204));
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', FakeEventSource);
});

afterEach(() => {
  vi.unstubAllGlobals();
  FakeEventSource.last = null;
});

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const sentBody = (call: number) => JSON.parse(String((fetchMock.mock.calls[call]![1] as RequestInit).body)) as unknown;

describe('request', () => {
  it('marks every request so the backend accepts it, and sends JSON', async () => {
    fetchMock.mockReturnValueOnce(reply(200, { ok: true }));
    expect(await request('/thing', { method: 'POST', body: { a: 1 } })).toEqual({ ok: true });
    const [url, init] = fetchMock.mock.calls[0]! as [string, RequestInit];
    expect(url).toBe('/api/thing');
    expect(init.credentials).toBe('include');
    expect(init.headers).toMatchObject({ 'X-Requested-With': 'fetch', 'Content-Type': 'application/json' });
  });

  it('turns the backend error into a code', async () => {
    fetchMock.mockReturnValueOnce(reply(409, { detail: { error: 'busy' } }));
    await expect(request('/calls', { method: 'POST' })).rejects.toMatchObject({ status: 409, code: 'busy' });
    fetchMock.mockReturnValueOnce(reply(502));
    await expect(request('/x')).rejects.toBeInstanceOf(ApiError);
  });
});

describe('ServerAuth', () => {
  const auth = new ServerAuth();

  it('says nobody is signed in on 401', async () => {
    fetchMock.mockReturnValueOnce(reply(401, { detail: { error: 'signed-out' } }));
    expect(await auth.currentUser()).toBeNull();
  });

  it('maps backend errors to the form’s messages', async () => {
    fetchMock.mockReturnValueOnce(reply(409, { detail: { error: 'email-taken' } }));
    await expect(auth.signUp('a@b.co', 'a long password!')).rejects.toMatchObject({ code: 'email-taken' });
    fetchMock.mockReturnValueOnce(reply(429, { detail: { error: 'too-many-attempts' } }));
    await expect(auth.logIn('a@b.co', 'x')).rejects.toMatchObject({ code: 'unavailable' });
  });
});

describe('LiveCall', () => {
  function fakePhone() {
    const line = { on: vi.fn(), disconnect: vi.fn(), mute: vi.fn() };
    return { phone: { connect: vi.fn(() => Promise.resolve(line)) } as unknown as VoicePhone, line };
  }

  async function start(mode: 'you' | 'ai' = 'you') {
    const { phone, line } = fakePhone();
    fetchMock.mockReturnValueOnce(reply(201, { id: 'x' }));
    const call = new LiveCall(
      { scenario: SCENARIOS.ride, twist: 'wrong-reference', previous: null, sound: false, mode },
      phone,
    );
    await settle();
    await settle();
    return { call, phone, line, events: FakeEventSource.last! };
  }

  it('starts the call on the server with its own id, then joins from the browser', async () => {
    const { call, phone, events } = await start('you');
    expect(sentBody(0)).toEqual({ id: call.id, scenario: 'ride', twist: 'wrong-reference', mode: 'you' });
    expect(events.url).toBe(`/api/calls/${call.id}/events`);
    expect(phone.connect).toHaveBeenCalledWith({ callId: call.id });
    expect(call.scripted).toBe(false);
  });

  it('a simulated caller needs no microphone; the browser listens only with sound on', async () => {
    const { phone } = await start('ai');
    expect(phone.connect).not.toHaveBeenCalled();
  });

  it('mutes and unmutes the actual browser voice connection', async () => {
    const { call, line } = await start();
    call.setMuted(true);
    call.setMuted(false);
    expect(line.mute.mock.calls).toEqual([[true], [false]]);
  });

  it('draws captions, the witness state and its notes from server events', async () => {
    const { call, events } = await start();
    events.emit({ type: 'caption', who: 'company', text: 'Hello, bookings.' });
    events.emit({ type: 'witness', state: 'listening' });
    const notes = { what: 'An email', due: null, need: 'Nothing', reference: '4186', previousReference: '4168', hedged: false };
    events.emit({ type: 'notes', notes });
    events.emit({ type: 'readBack' });
    const state = call.getState();
    expect(state.lines.at(-1)).toMatchObject({ who: 'company', text: 'Hello, bookings.' });
    expect(state.witness).toBe('listening');
    expect(state.next).toBe('recap');
    expect(state.notes).toEqual(notes);
    expect(state.readBack).toBe(true);
  });

  it('sends commands and typed remarks, and drops captions when the call ends', async () => {
    const { call, events, line } = await start();
    call.command('add');
    await settle();
    expect(fetchMock.mock.calls.at(-1)![0]).toBe(`/api/calls/${call.id}/command`);
    call.say('When will it come?', 'company');
    expect(sentBody(fetchMock.mock.calls.length - 1)).toEqual({ text: 'When will it come?', to: 'company' });
    events.emit({ type: 'caption', who: 'witness', text: 'I heard…' });
    events.emit({ type: 'ended', reason: 'hung_up' });
    expect(call.getState().phase).toBe('ended');
    expect(call.getState().lines).toEqual([]);
    expect(events.closed).toBe(true);
    expect(line.disconnect).toHaveBeenCalled();
  });

  it('explains why a call could not start', async () => {
    const { phone } = fakePhone();
    fetchMock.mockReturnValueOnce(reply(409, { detail: { error: 'busy' } }));
    const call = new LiveCall({ scenario: SCENARIOS.refund, twist: 'hedged', previous: null, sound: false }, phone);
    await settle();
    await settle();
    expect(call.getState().phase).toBe('ended');
    expect(call.getState().lines[0]?.text).toContain('Another test call is running');
  });

  it('knows the next step from the witness state', () => {
    expect([nextStep('off'), nextStep('waiting'), nextStep('listening'), nextStep('left')]).toEqual([
      'add',
      'introduce',
      'recap',
      'end',
    ]);
  });
});

describe('fetchPromises', () => {
  it('adds the scenario’s wording the backend leaves out', async () => {
    const record = {
      id: 'p1',
      scenarioId: 'ride',
      notes: { what: 'An email', due: null, need: 'Nothing', reference: '4186', previousReference: null, hedged: false },
      status: 'partial',
      told: null,
      checkAt: null,
      ringAt: null,
      missedCall: false,
      calledAt: '2027-01-07T15:30:00Z',
      createdAt: '2027-01-07T15:30:00Z',
      history: [],
    };
    fetchMock.mockReturnValueOnce(reply(200, { promises: [record, { ...record, id: 'p2', scenarioId: 'nope' }] }));
    const [promise, ...rest] = await fetchPromises();
    expect(rest).toEqual([]);
    expect(promise).toMatchObject({ company: 'Transport firm', told: SCENARIOS.ride.answers.partial.told });
  });
});
