import type { ReactNode } from 'react';
import styles from './Badge.module.css';

export type Tone = 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'witness';

interface BadgeProps {
  tone?: Tone;
  children: ReactNode;
  /** A dot before the words, for live states. */
  dot?: boolean;
  pulse?: boolean;
}

export function Badge({ tone = 'neutral', children, dot = false, pulse = false }: BadgeProps) {
  return (
    <span className={`${styles.badge} ${styles[tone]}`}>
      {dot && <span className={pulse ? `${styles.dot} ${styles.pulse}` : styles.dot} aria-hidden="true" />}
      {children}
    </span>
  );
}
