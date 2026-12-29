import type { ReactNode } from 'react';
import { Icon, type IconName } from './ui/Icon';
import styles from './ChoiceCard.module.css';

interface ChoiceCardProps {
  name: string;
  checked: boolean;
  onChoose: () => void;
  title: string;
  children: ReactNode;
  icon?: IconName;
  /** small: for a grid of options. */
  look?: 'card' | 'small';
}

export function ChoiceCard({ name, checked, onChoose, title, children, icon, look = 'card' }: ChoiceCardProps) {
  return (
    <label className={`${styles.choice} ${styles[look]}`} data-checked={checked}>
      {icon && (
        <span className={styles.icon}>
          <Icon name={icon} size={look === 'small' ? 20 : 24} />
        </span>
      )}
      <span className={styles.text}>
        <b>{title}</b>
        <span className={styles.detail}>{children}</span>
      </span>
      <input type="radio" name={name} checked={checked} onChange={onChoose} />
    </label>
  );
}
