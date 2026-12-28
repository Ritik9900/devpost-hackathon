/**
 * A voice line. Flat means quiet, tall means talking. The shape is drawn from a formula, so it
 * is the same on every visit and is decoration only: the words beside it carry the meaning.
 */
import { useEffect, useRef, type CSSProperties } from 'react';
import styles from './Wave.module.css';

export type Span = [from: number, to: number];

interface WaveProps {
  /** Any CSS colour. */
  color: string;
  /** Parts of the line where someone is talking, from 0 to 1. */
  talking?: Span[];
  /** Parts drawn in the witness's yellow. */
  noted?: Span[];
  bars?: number;
  seed?: number;
  /** Tallest bar, in pixels. */
  height?: number;
  moving?: boolean;
  faded?: boolean;
}

const inside = (at: number, spans: Span[]) => spans.some(([from, to]) => at >= from && at < to);
const shape = (index: number, seed: number) =>
  Math.abs(Math.sin(index * 1.73 + seed) * 0.6 + Math.sin(index * 0.61 + seed * 2.1) * 0.4);

export function Wave({
  color, talking = [], noted = [], bars = 64, seed = 1, height = 56, moving = false, faded = false,
}: WaveProps) {
  return (
    <div className={styles.wave} style={{ height, opacity: faded ? 0.35 : 1 }} aria-hidden="true">
      {Array.from({ length: bars }, (_, index) => {
        const at = index / bars;
        const loud = inside(at, talking);
        const style: CSSProperties = {
          height: loud ? 8 + Math.round(shape(index, seed) * (height - 8)) : 3,
          background: inside(at, noted) ? 'var(--witness)' : color,
          animationDelay: `${(index % 7) * 0.08}s`,
        };
        return <span key={index} className={moving && loud ? styles.moving : undefined} style={style} />;
      })}
    </div>
  );
}

/** The same line, driven by the microphone. */
export function LiveWave({
  color, readLevel, bars = 64, height = 56,
}: { color: string; readLevel: () => number; bars?: number; height?: number }) {
  const line = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let frame = 0;
    let level = 0;
    const draw = (time: number) => {
      level = Math.max(Math.min(1, readLevel() * 7), level * 0.88);
      const spans = line.current?.children ?? [];
      for (let index = 0; index < spans.length; index += 1) {
        const size = 3 + level * shape(index, time / 400) * (height - 3);
        (spans[index] as HTMLElement).style.height = `${size.toFixed(1)}px`;
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [readLevel, height]);

  return (
    <div ref={line} className={styles.wave} style={{ height }} aria-hidden="true">
      {Array.from({ length: bars }, (_, index) => (
        <span key={index} style={{ height: 3, background: color }} />
      ))}
    </div>
  );
}
