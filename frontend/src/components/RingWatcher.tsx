/** Opens the ringing screen when a follow-up is due, whatever page is showing. */
import { useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { isLive, phone } from '../services';
import { holdIncoming } from '../services/incoming';
import { useWorkspace } from '../state/workspaceContext';

export function RingWatcher() {
  const { promises, call } = useWorkspace();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const onCall = call?.getState().phase === 'live' && pathname === `/call/${call.id}`;

  // Live: the witness really rings this browser through Twilio.
  useEffect(() => {
    if (!isLive) return;
    return phone.onIncoming((incoming) => {
      // Never interrupt a call that is still going: the witness tries again later.
      if (onCall) {
        incoming.reject();
        return;
      }
      holdIncoming(incoming);
      void navigate('/followup/live');
    });
  }, [navigate, onCall]);

  // Preview: the follow-up is a timer in this tab.
  useEffect(() => {
    if (isLive) return;
    const waiting = promises.filter((promise) => promise.ringAt !== null);
    if (waiting.length === 0) return;
    const timer = setInterval(() => {
      const due = waiting.find((promise) => new Date(promise.ringAt!).getTime() <= Date.now());
      if (due && !onCall) void navigate(`/followup/${due.id}`);
    }, 1000);
    return () => clearInterval(timer);
  }, [promises, onCall, navigate]);

  return null;
}
