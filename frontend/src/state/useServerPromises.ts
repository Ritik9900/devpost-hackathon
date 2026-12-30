/** Promises and today's call allowance from the backend, kept fresh while anything is pending. */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { PromiseRecord } from '../domain/types';
import {
  cancelFollowUp,
  deleteAllPromises,
  FOLLOW_UP_REFUSALS,
  followUpNow,
  deletePromise,
  fetchCallsLeft,
  fetchPromises,
  stopFollowUps,
} from '../services/serverData';
import { ApiError } from '../services/api';

const POLL_MS = 15_000;
/** After a call, the backend saves its promise and schedules the follow-up within seconds. */
const AFTER_CALL_MS = [2_000, 6_000, 15_000];

export interface ServerPromises {
  promises: PromiseRecord[];
  callsLeft: number;
  refreshSoon: () => void;
  callStarted: () => void;
  remove: (id: string) => void;
  clear: () => Promise<void>;
  cancelFollowUp: (id: string) => void;
  stopFollowUps: () => Promise<void>;
  callNow: (id: string) => Promise<string | null>;
}

export function useServerPromises(enabled: boolean): ServerPromises {
  const [promises, setPromises] = useState<PromiseRecord[]>([]);
  const [callsLeft, setCallsLeft] = useState(0);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);

  const refresh = useCallback(async () => {
    if (!enabled) return;
    try {
      const [records, limits] = await Promise.all([fetchPromises(), fetchCallsLeft()]);
      setPromises(records);
      setCallsLeft(limits.callsLeft);
    } catch {
      // Offline or signed out: keep what is on screen and try again on the next poll.
    }
  }, [enabled]);

  useEffect(() => {
    if (!enabled) return;
    const first = setTimeout(() => void refresh(), 0);
    const poll = setInterval(() => void refresh(), POLL_MS);
    const pending = timers.current;
    return () => {
      clearTimeout(first);
      clearInterval(poll);
      pending.forEach(clearTimeout);
    };
  }, [enabled, refresh]);

  const act = useCallback(
    (work: Promise<void>) => {
      void work.catch(() => undefined).finally(() => void refresh());
    },
    [refresh],
  );

  const confirmChange = useCallback(async (work: Promise<void>) => {
    await work;
    await refresh();
  }, [refresh]);

  return useMemo(
    () => ({
      promises,
      callsLeft,
      refreshSoon: () => {
        timers.current.push(...AFTER_CALL_MS.map((ms) => setTimeout(() => void refresh(), ms)));
      },
      callStarted: () => setCallsLeft((left) => Math.max(0, left - 1)),
      remove: (id: string) => act(deletePromise(id)),
      clear: () => confirmChange(deleteAllPromises()),
      cancelFollowUp: (id: string) => act(cancelFollowUp(id)),
      stopFollowUps: () => confirmChange(stopFollowUps()),
      callNow: async (id: string) => {
        try {
          await followUpNow(id);
          void refresh();
          return null;
        } catch (error) {
          const code = error instanceof ApiError ? error.code : '';
          return FOLLOW_UP_REFUSALS[code] ?? 'The call couldn’t be placed. Please try again.';
        }
      },
    }),
    [promises, callsLeft, refresh, act, confirmChange],
  );
}
