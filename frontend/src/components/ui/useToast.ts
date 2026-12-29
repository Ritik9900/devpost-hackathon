import { useCallback, useEffect, useRef, useState } from 'react';

export interface ToastMessage {
  tone: 'success' | 'problem';
  text: string;
}

/** One short message at a time, announced politely, that clears itself after a few seconds. */
export function useToast(): [ToastMessage | null, (message: ToastMessage) => void, () => void] {
  const [message, setMessage] = useState<ToastMessage | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const clear = useCallback(() => setMessage(null), []);
  const show = useCallback((next: ToastMessage) => {
    if (timer.current) clearTimeout(timer.current);
    setMessage(next);
    timer.current = setTimeout(() => setMessage(null), next.tone === 'problem' ? 8000 : 5000);
  }, []);
  useEffect(() => () => void (timer.current && clearTimeout(timer.current)), []);
  return [message, show, clear];
}
