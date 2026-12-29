import { useRef, type ClipboardEvent, type KeyboardEvent } from 'react';
import styles from './CodeInput.module.css';

interface CodeInputProps {
  length?: number;
  value: string;
  onChange: (value: string) => void;
  label: string;
  disabled?: boolean;
}

/** A one-time code in separate boxes. Typing moves forward, Backspace moves back, paste fills all. */
export function CodeInput({ length = 6, value, onChange, label, disabled = false }: CodeInputProps) {
  const boxes = useRef<(HTMLInputElement | null)[]>([]);
  const digits = Array.from({ length }, (_, index) => value[index] ?? '');

  // The value never has gaps: a digit typed past the end goes in the first empty box, and
  // clearing a box clears the ones after it, so later digits never slide into new places.
  function clear(index: number) {
    onChange(value.slice(0, index));
  }

  function type(index: number, raw: string) {
    const digit = raw.replace(/\D/g, '').slice(-1);
    if (!digit) return;
    const at = Math.min(index, value.length);
    onChange((value.slice(0, at) + digit + value.slice(at + 1)).slice(0, length));
    boxes.current[Math.min(at + 1, length - 1)]?.focus();
  }

  function key(event: KeyboardEvent<HTMLInputElement>, index: number) {
    if (event.key === 'Backspace' && !digits[index] && index > 0) {
      event.preventDefault();
      clear(index - 1);
      boxes.current[index - 1]?.focus();
    } else if (event.key === 'ArrowLeft' && index > 0) {
      boxes.current[index - 1]?.focus();
    } else if (event.key === 'ArrowRight' && index < length - 1) {
      boxes.current[index + 1]?.focus();
    }
  }

  function paste(event: ClipboardEvent<HTMLInputElement>) {
    const pasted = event.clipboardData.getData('text').replace(/\D/g, '').slice(0, length);
    if (!pasted) return;
    event.preventDefault();
    onChange(pasted);
    boxes.current[Math.min(pasted.length, length - 1)]?.focus();
  }

  return (
    <fieldset className={styles.code} disabled={disabled}>
      <legend className="srOnly">{label}</legend>
      {digits.map((digit, index) => (
        <input
          key={index}
          ref={(element) => {
            boxes.current[index] = element;
          }}
          className={styles.box}
          inputMode="numeric"
          autoComplete={index === 0 ? 'one-time-code' : 'off'}
          maxLength={1}
          aria-label={`Digit ${index + 1} of ${length}`}
          value={digit}
          onChange={(event) => (event.target.value ? type(index, event.target.value) : clear(index))}
          onKeyDown={(event) => key(event, index)}
          onPaste={paste}
          onFocus={(event) => event.target.select()}
        />
      ))}
    </fieldset>
  );
}
