import { useEffect, useRef, type ReactNode } from 'react';
import { Button } from './Button';
import styles from './ConfirmDialog.module.css';

interface ConfirmDialogProps {
  title: string;
  children: ReactNode;
  confirm: string;
  cancel: string;
  onConfirm: () => void;
  onClose: () => void;
}

/** Render it only while it should be open. Closing it returns focus to the button that opened it. */
export function ConfirmDialog({ title, children, confirm, cancel, onConfirm, onClose }: ConfirmDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => dialog.current?.showModal(), []);

  const close = () => dialog.current?.close();

  return (
    <dialog ref={dialog} className={styles.dialog} onClose={onClose} aria-labelledby="confirm-title">
      <h2 id="confirm-title">{title}</h2>
      <p>{children}</p>
      <div className={styles.actions}>
        <Button
          look="danger"
          onClick={() => {
            onConfirm();
            close();
          }}
        >
          {confirm}
        </Button>
        <Button look="darkOutline" onClick={close}>
          {cancel}
        </Button>
      </div>
    </dialog>
  );
}
