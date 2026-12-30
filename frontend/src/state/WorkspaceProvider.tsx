/** Everything that belongs to one logged-in user: preferences, promises and the current call. */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useLocation } from 'react-router-dom';
import { config } from '../config';
import { isFresh, promiseFromCall, putOff, withoutFollowUp, withResult } from '../domain/promises';
import type { PromiseRecord } from '../domain/types';
import { calls, isLive, phone, sampleCalls } from '../services';
import { useServerPromises } from './useServerPromises';
import type { CallSession } from '../services/calls';
import { readStored, writeStored } from '../services/storage';
import { WorkspaceContext, type NewCall, type Preferences, type Workspace } from './workspaceContext';

const DEFAULTS: Preferences = { mode: 'tap', followUps: false, sound: true, microphoneId: '' };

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
  const [localPromises, setPromises] = useState<PromiseRecord[]>(() => (isLive ? [] : loadPromises(keys.promises)));
  const server = useServerPromises(isLive);
  const promises = isLive ? server.promises : localPromises;
  const [usage, setUsage] = useState<Usage>(() => loadUsage(keys.usage));
  const [call, setCall] = useState<CallSession | null>(null);
  const callRef = useRef<CallSession | null>(null);
  const [canRing, setCanRing] = useState<boolean | null>(isLive ? null : true);

  useEffect(() => void writeStored(keys.preferences, preferences), [keys, preferences]);
  useEffect(() => {
    if (!isLive) writeStored(keys.promises, localPromises);
  }, [keys, localPromises]);
  // Live: be reachable for the witness's follow-up call while logged in.
  useEffect(() => {
    if (!isLive) return;
    // Fails when the server has no browser calling set up; the pages then say so.
    void phone.register().then(
      () => setCanRing(true),
      () => setCanRing(false),
    );
    return () => phone.shutdown();
  }, []);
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

  const callsLeft = isLive ? server.callsLeft : Math.max(0, config.dailyCallLimit - usage.count);
  const activeConsent = useRef<{ allowed: boolean } | null>(null);

  const startCall = useCallback(
    ({ sample = false, allowFollowUp = false, ...options }: NewCall): string | null => {
      if (!sample && callsLeft === 0) return null;
      callRef.current?.hangUp();
      const consent = { allowed: allowFollowUp };
      activeConsent.current = consent;
      const session = (sample ? sampleCalls : calls).start({ ...options, sound: preferences.sound });
      const stop = session.subscribe(() => {
        const { phase, notes, readBack } = session.getState();
        if (phase !== 'ended') return;
        stop();
        if (isLive && !sample) {
          // The backend saves the promise and schedules the follow-up as the call ends.
          server.refreshSoon();
          return;
        }
        if (!notes) return;
        const saved = promiseFromCall(
          { id: session.id, scenario: session.scenario, notes, readBack, calledAt: session.calledAt, previous: session.previous },
          {
            allowed: consent.allowed && config.callbacksEnabled,
            delaySeconds: config.followUpSeconds,
            now: new Date(),
          },
        );
        setPromises((all) => [saved, ...all]);
      });
      callRef.current = session;
      setCall(session);
      storePreferences((current) => ({ ...current, followUps: allowFollowUp }));
      if (!sample && !isLive) setUsage(({ day, count }) => ({ day, count: count + 1 }));
      if (!sample && isLive) server.callStarted();
      return session.id;
    },
    [callsLeft, preferences.sound, server],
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
      refresh: () => (isLive ? server.refreshSoon() : undefined),
      removePromise: (id) =>
        isLive ? server.remove(id) : setPromises((all) => all.filter((promise) => promise.id !== id)),
      clearPromises: async () => {
        if (isLive) await server.clear();
        else setPromises([]);
      },
      call,
      callsLeft,
      canRing,
      startCall,
      // Live, the real follow-up call records results on the server, so these only refresh.
      followUps: isLive
        ? {
            recordResult: () => server.refreshSoon(),
            ringing: () => undefined,
            missed: () => server.refreshSoon(),
            putOff: () => server.refreshSoon(),
            cancel: (id) => server.cancelFollowUp(id),
            stopAll: async () => {
              await server.stopFollowUps();
              setPreferences({ followUps: false });
            },
            callNow: (id) => server.callNow(id),
          }
        : {
            recordResult: (id, status, told) => change(id, (promise) => withResult(promise, status, told)),
            ringing: (id) => change(id, (promise) => ({ ...promise, ringAt: null })),
            missed: (id) => change(id, (promise) => ({ ...promise, ringAt: null, missedCall: true })),
            putOff: (id) => change(id, (promise) => putOff(promise, new Date(), config.followUpSeconds)),
            cancel: (id) => change(id, withoutFollowUp),
            stopAll: async () => {
              if (activeConsent.current) activeConsent.current.allowed = false;
              setPreferences({ followUps: false });
              setPromises((all) => all.map(withoutFollowUp));
            },
            // Preview: ring this tab in a moment.
            callNow: (id) => {
              change(id, (promise) => ({ ...promise, ringAt: new Date(Date.now() + 1000).toISOString() }));
              return Promise.resolve(null);
            },
          },
    }),
    [preferences, setPreferences, promises, call, callsLeft, canRing, startCall, change, server],
  );

  return <WorkspaceContext value={value}>{children}</WorkspaceContext>;
}
