import type { ReactNode } from 'react';
import styles from './ChoiceCard.module.css';

interface ChoiceCardProps {
  name: string;
  checked: boolean;
  onChoose: () => void;
  title: string;
  children: ReactNode;
  /** row: joined to its neighbours. small: for a grid of options. */
  look?: 'card' | 'row' | 'small';
}

export function ChoiceCard({ name, checked, onChoose, title, children, look = 'card' }: ChoiceCardProps) {
  return (
    <label className={`${styles.choice} ${styles[look]}`} data-checked={checked}>
      <input type="radio" name={name} checked={checked} onChange={onChoose} />
      <span>
        <b>{title}</b>
        <span className={styles.detail}>{children}</span>
      </span>
    </label>
  );
}
