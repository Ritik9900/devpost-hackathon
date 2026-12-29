import type { ReactNode } from 'react';
import { Icon, type IconName } from './Icon';
import styles from './StatTile.module.css';

interface StatTileProps {
  label: string;
  value: ReactNode;
  icon?: IconName;
  hint?: string;
  tone?: 'default' | 'attention';
}

export function StatTile({ label, value, icon, hint, tone = 'default' }: StatTileProps) {
  return (
    <div className={tone === 'attention' ? `${styles.tile} ${styles.attention}` : styles.tile}>
      <div className={styles.top}>
        <span className={styles.label}>{label}</span>
        {icon && <Icon name={icon} size={18} className={styles.icon} />}
      </div>
      <span className={styles.value}>{value}</span>
      {hint && <span className={styles.hint}>{hint}</span>}
    </div>
  );
}
