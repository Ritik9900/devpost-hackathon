import type { ReactNode } from 'react';
import styles from './Card.module.css';

interface CardProps {
  title?: ReactNode;
  description?: ReactNode;
  /** Shown at the right of the header, such as a button or a count. */
  actions?: ReactNode;
  children: ReactNode;
  /** flush: the body touches the edges, for tables and lists. */
  padding?: 'normal' | 'flush';
  className?: string;
  as?: 'section' | 'article' | 'div';
  labelledBy?: string;
}

export function Card({
  title,
  description,
  actions,
  children,
  padding = 'normal',
  className,
  as: Tag = 'section',
  labelledBy,
}: CardProps) {
  const hasHeader = Boolean(title || actions);
  return (
    <Tag className={[styles.card, className].filter(Boolean).join(' ')} aria-labelledby={labelledBy}>
      {hasHeader && (
        <header className={styles.header}>
          <div className={styles.heading}>
            {title && (
              <h2 id={labelledBy} className={styles.title}>
                {title}
              </h2>
            )}
            {description && <p className={styles.description}>{description}</p>}
          </div>
          {actions && <div className={styles.actions}>{actions}</div>}
        </header>
      )}
      <div className={padding === 'flush' ? styles.flush : styles.body}>{children}</div>
    </Tag>
  );
}
