/** Holds the follow-up call that is ringing this browser, between the ring and the answer. */
import type { Call } from '@twilio/voice-sdk';

let ringing: Call | null = null;

export function holdIncoming(call: Call): void {
  ringing = call;
  const forget = () => {
    if (ringing === call) ringing = null;
  };
  call.on('cancel', forget);
  call.on('disconnect', forget);
  call.on('reject', forget);
}

export function ringingCall(): Call | null {
  return ringing;
}
