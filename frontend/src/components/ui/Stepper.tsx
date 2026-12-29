import { Icon } from './Icon';
import styles from './Stepper.module.css';

interface StepperProps {
  label: string;
  steps: string[];
  /** The step in progress, from 0. Past the end means that every step is done. */
  current: number;
  onDark?: boolean;
}

/** Where you are in a short sequence. */
export function Stepper({ label, steps, current, onDark = false }: StepperProps) {
  return (
    <ol className={onDark ? `${styles.steps} ${styles.dark}` : styles.steps} aria-label={label}>
      {steps.map((step, index) => (
        <li
          key={step}
          data-state={index < current ? 'done' : index === current ? 'current' : 'todo'}
          aria-current={index === current ? 'step' : undefined}
        >
          <span className={styles.mark} aria-hidden="true">
            {index < current ? <Icon name="check" size={14} /> : index + 1}
          </span>
          <span className={styles.name}>
            {step}
            {index < current && <span className="srOnly">, done</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}
