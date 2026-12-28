/**
 * Opens the microphone and measures loudness. Audio never leaves the browser and is never
 * recorded: this only reports how loud it is and when someone stops talking.
 */
import { useCallback, useEffect, useRef, useState } from 'react';

export type MicrophoneStatus = 'off' | 'asking' | 'on' | 'blocked' | 'missing';

/** Chosen by ear on laptop microphones with echo cancellation on. */
const SPEECH_LEVEL = 0.03;
const SPEECH_MS = 250;
const SILENCE_MS = 900;

interface Options {
  enabled: boolean;
  deviceId: string;
  muted?: boolean;
  /** Called after someone speaks and then stops. */
  onSpoken?: () => void;
}

export interface Microphone {
  status: MicrophoneStatus;
  devices: MediaDeviceInfo[];
  /** Reads the loudness now, from 0 to 1. Safe to call on every frame. */
  readLevel: () => number;
  retry: () => void;
}

export function useMicrophone({ enabled, deviceId, muted = false, onSpoken }: Options): Microphone {
  const [status, setStatus] = useState<MicrophoneStatus>('off');
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [attempt, setAttempt] = useState(0);
  const analyser = useRef<AnalyserNode | null>(null);
  const mutedRef = useRef(muted);
  const spokenRef = useRef(onSpoken);

  useEffect(() => {
    mutedRef.current = muted;
    spokenRef.current = onSpoken;
  }, [muted, onSpoken]);

  const readLevel = useCallback(() => {
    if (!analyser.current || mutedRef.current) return 0;
    const samples = new Float32Array(analyser.current.fftSize);
    analyser.current.getFloatTimeDomainData(samples);
    return Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length);
  }, []);

  useEffect(() => {
    if (!enabled) return;
    let closed = false;
    let stream: MediaStream | null = null;
    let context: AudioContext | null = null;
    let timer: ReturnType<typeof setInterval> | undefined;

    async function open() {
      if (!navigator.mediaDevices?.getUserMedia) {
        setStatus('missing');
        return;
      }
      setStatus('asking');
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, ...(deviceId && { deviceId: { ideal: deviceId } }) },
        });
        const found = await navigator.mediaDevices.enumerateDevices();
        if (closed) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        context = new AudioContext();
        analyser.current = context.createAnalyser();
        analyser.current.fftSize = 1024;
        context.createMediaStreamSource(stream).connect(analyser.current);
        setDevices(found.filter((device) => device.kind === 'audioinput'));
        setStatus('on');

        let loudFor = 0;
        let quietFor = 0;
        timer = setInterval(() => {
          if (readLevel() > SPEECH_LEVEL) {
            loudFor += 50;
            quietFor = 0;
          } else {
            quietFor += 50;
            if (quietFor < SILENCE_MS) return;
            if (loudFor >= SPEECH_MS) spokenRef.current?.();
            loudFor = 0;
          }
        }, 50);
      } catch (error) {
        if (closed) return;
        const name = error instanceof DOMException ? error.name : '';
        setStatus(name === 'NotFoundError' ? 'missing' : 'blocked');
      }
    }

    void open();
    return () => {
      closed = true;
      clearInterval(timer);
      stream?.getTracks().forEach((track) => track.stop());
      void context?.close();
      analyser.current = null;
      setStatus('off');
    };
  }, [enabled, deviceId, attempt, readLevel]);

  return { status, devices, readLevel, retry: () => setAttempt((count) => count + 1) };
}
