/**
 * Reads the company's and the witness's lines aloud with the browser's own voices.
 * Only voices installed on the device are used, because remote ones send the text to a
 * speech service.
 */
import type { Party } from '../domain/types';

const PITCH: Record<Party, number> = { witness: 1, company: 0.85, you: 1.15 };

export class Speaker {
  private enabled = true;
  private voices: SpeechSynthesisVoice[] = [];
  private stopCurrent: (() => void) | null = null;
  private readonly synth: SpeechSynthesis | null;

  constructor() {
    this.synth = typeof window !== 'undefined' && 'speechSynthesis' in window ? window.speechSynthesis : null;
    if (!this.synth) return;
    this.loadVoices();
    this.synth.addEventListener?.('voiceschanged', () => this.loadVoices());
    window.addEventListener('pagehide', () => this.stop());
  }

  private loadVoices(): void {
    this.voices = (this.synth?.getVoices() ?? []).filter(
      (voice) => voice.localService && voice.lang.startsWith('en'),
    );
  }

  get available(): boolean {
    return this.voices.length > 0;
  }

  setEnabled(enabled: boolean): void {
    this.enabled = enabled;
    if (!enabled) this.stop();
  }

  /** Ends the current line at once. Its promise resolves. */
  stop(): void {
    this.synth?.cancel();
    this.stopCurrent?.();
  }

  /** Resolves when the line ends, or after a comfortable reading time when there is no voice. */
  say(text: string, who: Party): Promise<void> {
    this.stop();
    const words = text.split(/\s+/).length;
    return new Promise((resolve) => {
      const finish = () => {
        clearTimeout(timer);
        this.stopCurrent = null;
        resolve();
      };
      const aloud = this.synth && this.enabled && who !== 'you' && this.available;
      // Some browsers never report the end of a line, so there is always a time limit.
      const timer = setTimeout(finish, aloud ? 4000 + words * 650 : 600 + words * 170);
      this.stopCurrent = finish;
      if (!aloud || !this.synth) return;

      const utterance = new SpeechSynthesisUtterance(text.replace(/[[\]]/g, ''));
      const voice = this.voices[(who === 'witness' ? 0 : 1) % this.voices.length]!;
      utterance.voice = voice;
      utterance.lang = voice.lang;
      utterance.pitch = PITCH[who];
      utterance.onend = finish;
      utterance.onerror = finish;
      this.synth.speak(utterance);
    });
  }
}
