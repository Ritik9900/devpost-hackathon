import { useEffect, useState } from 'react';

/** Whole seconds until an ISO time, or null when there is no time to wait for. */
export function useCountdown(until: string | null): number | null {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!until) return;
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [until]);

  return until ? Math.max(0, Math.ceil((new Date(until).getTime() - now) / 1000)) : null;
}
