import type { ReactNode } from 'react';
import styles from './Notice.module.css';

/** problem: something is blocked. witness: news from the witness. info: everything else. */
type Tone = 'problem' | 'witness' | 'info';

interface NoticeProps {
  title: string;
  tone?: Tone;
  children: ReactNode;
  actions?: ReactNode;
  /** Announce it as soon as it appears. */
  urgent?: boolean;
}

export function Notice({ title, tone = 'info', children, actions, urgent = false }: NoticeProps) {
  return (
    <section className={`${styles.notice} ${styles[tone]}`} role={urgent ? 'alert' : undefined}>
      <h2>{title}</h2>
      <p>{children}</p>
      {actions && <div className={styles.actions}>{actions}</div>}
    </section>
  );
}
