/** Opens the ringing screen when a follow-up is due, whatever page is showing. */
import { useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useWorkspace } from '../state/workspaceContext';

export function RingWatcher() {
  const { promises, call } = useWorkspace();
  const navigate = useNavigate();
  const { pathname } = useLocation();

  useEffect(() => {
    const waiting = promises.filter((promise) => promise.ringAt !== null);
    if (waiting.length === 0) return;
    const timer = setInterval(() => {
      // Never interrupt a call that is still going.
      const onCall = call?.getState().phase === 'live' && pathname === `/call/${call.id}`;
      const due = waiting.find((promise) => new Date(promise.ringAt!).getTime() <= Date.now());
      if (due && !onCall) void navigate(`/followup/${due.id}`);
    }, 1000);
    return () => clearInterval(timer);
  }, [promises, call, pathname, navigate]);

  return null;
}
