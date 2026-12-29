/** A promise on one day, and the witness's question on another. */
import styles from './PromiseExample.module.css';

interface PromiseExampleProps {
  said: string;
  promise: string;
  asked: string;
  question: string;
}

export function PromiseExample({ said, promise, asked, question }: PromiseExampleProps) {
  return (
    <>
      <div>
        <p className={styles.when}>{said}</p>
        <p className={styles.words}>“{promise}”</p>
      </div>
      <div>
        <p className={styles.when}>{asked}</p>
        <p className={`${styles.words} ${styles.witness}`}>“{question}”</p>
      </div>
    </>
  );
}
