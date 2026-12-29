/**
 * This browser as a phone, through the Twilio Voice SDK. It places calls only through the
 * backend's TwiML App, which decides where they go, and it rings when the witness calls back.
 */
import type { Call, Device } from '@twilio/voice-sdk';
import { request } from './api';

interface TokenReply {
  token: string;
  identity: string;
}

export type IncomingListener = (call: Call) => void;

export class VoicePhone {
  private device: Device | null = null;
  private starting: Promise<Device> | null = null;
  private readonly incoming = new Set<IncomingListener>();

  private async token(): Promise<string> {
    const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    return (await request<TokenReply>('/voice/token', { method: 'POST', body: { timeZone } })).token;
  }

  private ready(): Promise<Device> {
    if (this.device) return Promise.resolve(this.device);
    // The SDK is loaded only when a live call needs it, so preview pages stay small.
    this.starting ??= Promise.all([this.token(), import('@twilio/voice-sdk')]).then(([token, sdk]) => {
      const device = new sdk.Device(token, { logLevel: 'error', closeProtection: true });
      device.on('tokenWillExpire', () => {
        void this.token().then((fresh) => device.updateToken(fresh));
      });
      device.on('incoming', (call: Call) => this.incoming.forEach((listener) => listener(call)));
      this.device = device;
      return device;
    });
    return this.starting.catch((error: unknown) => {
      this.starting = null;
      throw error;
    });
  }

  /** Call through the TwiML App. `params` reach the backend's webhook as form fields. */
  async connect(params: Record<string, string>): Promise<Call> {
    return (await this.ready()).connect({ params });
  }

  /** Be reachable for the witness's follow-up call. */
  async register(): Promise<void> {
    const device = await this.ready();
    if (device.state !== 'registered') await device.register();
  }

  onIncoming(listener: IncomingListener): () => void {
    this.incoming.add(listener);
    return () => this.incoming.delete(listener);
  }

  /** On logging out: drop the token and stop ringing. */
  shutdown(): void {
    this.device?.destroy();
    this.device = null;
    this.starting = null;
  }
}
