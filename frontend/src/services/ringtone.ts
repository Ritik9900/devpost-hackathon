/** A soft two-note ring. Returns a function that stops it. */
export function startRingtone(): () => void {
  let context: AudioContext;
  try {
    context = new AudioContext();
  } catch {
    return () => undefined;
  }

  const ring = () => {
    [0, 0.45].forEach((delay, index) => {
      const start = context.currentTime + delay;
      const tone = context.createOscillator();
      const volume = context.createGain();
      tone.frequency.value = index === 0 ? 523 : 659;
      volume.gain.setValueAtTime(0, start);
      volume.gain.linearRampToValueAtTime(0.12, start + 0.04);
      volume.gain.exponentialRampToValueAtTime(0.001, start + 0.4);
      tone.connect(volume).connect(context.destination);
      tone.start(start);
      tone.stop(start + 0.42);
    });
  };

  ring();
  const timer = setInterval(ring, 2400);
  return () => {
    clearInterval(timer);
    void context.close();
  };
}
