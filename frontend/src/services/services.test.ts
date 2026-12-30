import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { config } from '../config';
import { SCENARIOS } from '../domain/scenarios';
import type { Twist } from '../domain/types';
import { BrowserAuth } from './browserAuth';
import { ScriptedCalls } from './scriptedCall';
import type { Speaker } from './speaker';

describe('BrowserAuth', () => {
  const auth = new BrowserAuth();

  it('signs up, remembers the session, and logs in again', async () => {
    const user = await auth.signUp(' Sam@Example.com ', 'four quiet paper boats');
    expect(user.email).toBe('sam@example.com');
    expect(await auth.currentUser()).toEqual(user);
    await auth.logOut();
    expect(await auth.currentUser()).toBeNull();
    expect(await auth.logIn('sam@example.com', 'four quiet paper boats')).toEqual(user);
  });

  it('never stores the password', async () => {
    await auth.signUp('sam@example.com', 'four quiet paper boats');
    expect(JSON.stringify({ ...localStorage })).not.toContain('four quiet');
  });

  it('gives the same error for a wrong password and an unknown email', async () => {
    await auth.signUp('sam@example.com', 'four quiet paper boats');
    await expect(auth.logIn('sam@example.com', 'wrong')).rejects.toMatchObject({ code: 'wrong-details' });
    await expect(auth.logIn('alex@example.com', 'wrong')).rejects.toMatchObject({ code: 'wrong-details' });
    await expect(auth.signUp('SAM@example.com', 'another long password')).rejects.toMatchObject({ code: 'email-taken' });
  });
});

describe('ScriptedCalls', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  const silent = { setEnabled: vi.fn(), stop: vi.fn(), say: () => Promise.resolve() } as unknown as Speaker;
  const settle = () => vi.advanceTimersByTimeAsync(0);

  async function startCall(twist: Twist = 'wrong-reference') {
    const call = new ScriptedCalls(silent).start({ scenario: SCENARIOS.refund, twist, previous: null, sound: false });
    await settle();
    const send = async (action: () => void) => {
      action();
      await settle();
    };
    return { call, send };
  }

  it('stays silent through ordinary talk', async () => {
    const { call, send } = await startCall();
    await send(() => call.command('add'));
    const before = call.getState().lines.filter((line) => line.who === 'witness').length;
    await send(() => call.say('Could you send someone?', 'company'));
    await send(() => call.say('It has been a long week.', 'company'));
    expect(call.getState().lines.filter((line) => line.who === 'witness')).toHaveLength(before);
    expect(call.getState().notes!.reference).toBe('4729');
  });

  it('discloses automatically and does not have notes while the announcement is playing', async () => {
    const { call, send } = await startCall();
    let finishAnnouncement!: () => void;
    const announcement = new Promise<void>((resolve) => { finishAnnouncement = resolve; });
    const say = vi.spyOn(silent, 'say').mockReturnValueOnce(announcement);
    await send(() => call.command('add'));
    expect(call.getState()).toMatchObject({ witness: 'waiting', notes: null });
    expect(call.getState().lines.at(-1)?.text).toContain('I’m an AI');
    finishAnnouncement();
    await settle();
    expect(call.getState()).toMatchObject({ witness: 'listening', notes: { reference: '4729' } });
    say.mockRestore();
  });

  it('takes a typed correction', async () => {
    const { call, send } = await startCall('hedged');
    await send(() => call.command('add'));
    await send(() => call.say('change the reference to 1234', 'witness'));
    expect(call.getState().notes).toMatchObject({ reference: '1234', previousReference: '4792' });
  });

  it.each(['company', 'witness'] as const)('leaves when someone objects to the %s', async (to) => {
    const { call, send } = await startCall();
    await send(() => call.command('add'));
    await send(() => call.say('Actually, I don’t want an AI on this call', to));
    expect(call.getState()).toMatchObject({ witness: 'left', notes: null });
  });

  it('drops the captions but keeps the notes when the call ends', async () => {
    const { call, send } = await startCall();
    await send(() => call.command('add'));
    call.hangUp();
    expect(call.getState()).toMatchObject({ phase: 'ended', lines: [] });
    expect(call.getState().notes).not.toBeNull();
  });

  it('warns, then ends the call at the time limit', async () => {
    const { call } = await startCall();
    await vi.advanceTimersByTimeAsync((config.maxCallMinutes - config.warnBeforeEndMinutes) * 60_000);
    expect(call.getState().nearlyOver).toBe(true);
    await vi.advanceTimersByTimeAsync(config.warnBeforeEndMinutes * 60_000);
    expect(call.getState().phase).toBe('ended');
  });
});
