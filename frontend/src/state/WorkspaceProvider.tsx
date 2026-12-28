/** Everything that belongs to one logged-in user: preferences, promises and the current call. */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useLocation } from 'react-router-dom';
import { config } from '../config';
import { isFresh, promiseFromCall, putOff, withoutFollowUp, withResult } from '../domain/promises';
import type { PromiseRecord } from '../domain/types';
import { calls, sampleCalls } from '../services';
import type { CallSession } from '../services/calls';
import { readStored, writeStored } from '../services/storage';
import { WorkspaceContext, type NewCall, type Preferences, type Workspace } from './workspaceContext';

const DEFAULTS: Preferences = { mode: 'speak', followUps: true, sound: true, microphoneId: '' };

interface Usage {
  day: string;
  count: number;
}

function loadPromises(key: string): PromiseRecord[] {
  const stored = readStored(key);
  if (!Array.isArray(stored)) return [];
  const now = new Date();
  return (stored as PromiseRecord[]).filter((item) => isFresh(item, now, config.testDataHours));
}

function loadUsage(key: string): Usage {
  const stored = readStored(key) as Usage | null;
  const day = new Date().toDateString();
  return stored?.day === day && Number.isFinite(stored.count) ? stored : { day, count: 0 };
}

export function WorkspaceProvider({ userId, children }: { userId: string; children: ReactNode }) {
  const keys = useMemo(
    () => ({ preferences: `${userId}:preferences`, promises: `${userId}:promises`, usage: `${userId}:usage` }),
    [userId],
  );
  const [preferences, storePreferences] = useState<Preferences>(() => ({
    ...DEFAULTS,
    ...(readStored(keys.preferences) as Partial<Preferences> | null),
  }));
  const [promises, setPromises] = useState<PromiseRecord[]>(() => loadPromises(keys.promises));
  const [usage, setUsage] = useState<Usage>(() => loadUsage(keys.usage));
  const [call, setCall] = useState<CallSession | null>(null);
  const callRef = useRef<CallSession | null>(null);

  useEffect(() => void writeStored(keys.preferences, preferences), [keys, preferences]);
  useEffect(() => void writeStored(keys.promises, promises), [keys, promises]);
  useEffect(() => void writeStored(keys.usage, usage), [keys, usage]);

  // Leaving the call screen, or logging out, hangs up.
  const { pathname } = useLocation();
  useEffect(() => {
    const active = callRef.current;
    if (active && pathname !== `/call/${active.id}`) active.hangUp();
  }, [pathname]);
  useEffect(() => () => callRef.current?.hangUp(), []);

  const change = useCallback((id: string, update: (promise: PromiseRecord) => PromiseRecord) => {
    setPromises((all) => all.map((promise) => (promise.id === id ? update(promise) : promise)));
  }, []);

  const followUpsAllowed = useRef(preferences.followUps);
  useEffect(() => {
    followUpsAllowed.current = preferences.followUps;
  }, [preferences.followUps]);

  const callsLeft = Math.max(0, config.dailyCallLimit - usage.count);

  const startCall = useCallback(
    ({ sample = false, ...options }: NewCall): string | null => {
      if (!sample && callsLeft === 0) return null;
      callRef.current?.hangUp();
      const session = (sample ? sampleCalls : calls).start({ ...options, sound: preferences.sound });
      const stop = session.subscribe(() => {
        const { phase, notes, readBack } = session.getState();
        if (phase !== 'ended') return;
        stop();
        if (!notes) return;
        const saved = promiseFromCall(
          { id: session.id, scenario: session.scenario, notes, readBack, calledAt: session.calledAt, previous: session.previous },
          {
            allowed: followUpsAllowed.current && config.callbacksEnabled,
            delaySeconds: config.followUpSeconds,
            now: new Date(),
          },
        );
        setPromises((all) => [saved, ...all]);
      });
      callRef.current = session;
      setCall(session);
      if (!sample) setUsage(({ day, count }) => ({ day, count: count + 1 }));
      return session.id;
    },
    [callsLeft, preferences.sound],
  );

  const setPreferences = useCallback(
    (next: Partial<Preferences>) => storePreferences((current) => ({ ...current, ...next })),
    [],
  );

  const value = useMemo<Workspace>(
    () => ({
      preferences,
      setPreferences,
      promises,
      removePromise: (id) => setPromises((all) => all.filter((promise) => promise.id !== id)),
      clearPromises: () => setPromises([]),
      call,
      callsLeft,
      startCall,
      followUps: {
        recordResult: (id, status, told) => change(id, (promise) => withResult(promise, status, told)),
        ringing: (id) => change(id, (promise) => ({ ...promise, ringAt: null })),
        missed: (id) => change(id, (promise) => ({ ...promise, ringAt: null, missedCall: true })),
        putOff: (id) => change(id, (promise) => putOff(promise, new Date(), config.followUpSeconds)),
        cancel: (id) => change(id, withoutFollowUp),
        stopAll: () => {
          setPreferences({ followUps: false });
          setPromises((all) => all.map(withoutFollowUp));
        },
      },
    }),
    [preferences, setPreferences, promises, call, callsLeft, startCall, change],
  );

  return <WorkspaceContext value={value}>{children}</WorkspaceContext>;
}
