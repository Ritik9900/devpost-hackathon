/** A promise on one day, and the witness's question on another. */
import styles from './PromiseExample.module.css';
import { Wave } from './Wave';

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
        <Wave color="var(--company)" bars={56} seed={2} talking={[[0.04, 0.87]]} />
      </div>
      <div>
        <p className={styles.when}>{asked}</p>
        <p className={`${styles.words} ${styles.witness}`}>“{question}”</p>
        <Wave color="var(--witness)" bars={56} seed={5} talking={[[0.04, 0.55]]} />
      </div>
    </>
  );
}
