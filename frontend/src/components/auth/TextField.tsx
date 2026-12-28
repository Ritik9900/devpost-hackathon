import { useId, useState, type InputHTMLAttributes, type ReactNode } from 'react';
import { Button } from '../Button';
import styles from './TextField.module.css';

interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'onChange' | 'value'> {
  label: string;
  value: string;
  onChange: (value: string) => void;
  /** Shown under the field, and marks it as wrong. */
  error?: ReactNode;
  /** Marks the field as wrong when the message is somewhere else. */
  invalid?: boolean;
  hint?: ReactNode;
}

export function TextField({ label, value, onChange, error, invalid = false, hint, ...input }: TextFieldProps) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className={styles.label}>
        {label}
      </label>
      <input
        {...input}
        id={id}
        className={styles.input}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={invalid || Boolean(error)}
        aria-describedby={`${id}-help`}
      />
      <div id={`${id}-help`} aria-live="polite">
        {error ? <p className={styles.error}>{error}</p> : hint}
      </div>
    </div>
  );
}

export function PasswordField({ label, value, onChange, error, invalid = false, hint, ...input }: TextFieldProps) {
  const id = useId();
  const [shown, setShown] = useState(false);
  return (
    <div>
      <label htmlFor={id} className={styles.label}>
        {label}
      </label>
      <div className={styles.password}>
        <input
          {...input}
          id={id}
          type={shown ? 'text' : 'password'}
          className={styles.input}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          aria-invalid={invalid || Boolean(error)}
          aria-describedby={`${id}-help`}
        />
        <Button
          look="text"
          className={styles.show}
          aria-label={shown ? 'Hide password' : 'Show password'}
          onClick={() => setShown(!shown)}
        >
          {shown ? 'Hide' : 'Show'}
        </Button>
      </div>
      <div id={`${id}-help`} aria-live="polite">
        {error ? <p className={styles.error}>{error}</p> : hint}
      </div>
    </div>
  );
}
