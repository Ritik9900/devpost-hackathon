/** White on the left for the task, navy on the right for context. */
import type { ReactNode } from 'react';
import { Logo } from './Logo';
import styles from './SplitLayout.module.css';

interface SplitLayoutProps {
  corner: ReactNode;
  children: ReactNode;
  aside: ReactNode;
  asideLabel: string;
  /** Forms read better in a narrower column. */
  narrow?: boolean;
}

export function SplitLayout({ corner, children, aside, asideLabel, narrow = false }: SplitLayoutProps) {
  return (
    <div className={styles.split}>
      <div className={styles.task}>
        <header className={styles.top}>
          <Logo />
          <span className={styles.corner}>{corner}</span>
        </header>
        <main id="main" className={narrow ? styles.narrow : styles.content}>
          {children}
        </main>
      </div>
      <aside aria-label={asideLabel} className={styles.aside}>
        {aside}
      </aside>
    </div>
  );
}
