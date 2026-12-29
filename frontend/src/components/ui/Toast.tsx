import { Icon } from './Icon';
import type { ToastMessage } from './useToast';
import styles from './Toast.module.css';

export function Toast({ message, onClose }: { message: ToastMessage | null; onClose: () => void }) {
  return (
    <div className={styles.region} role="status" aria-live="polite">
      {message && (
        <div className={`${styles.toast} ${styles[message.tone]}`}>
          <Icon name={message.tone === 'success' ? 'check' : 'alert'} size={18} />
          <span>{message.text}</span>
          <button type="button" className={styles.close} onClick={onClose} aria-label="Dismiss">
            <Icon name="close" size={16} />
          </button>
        </div>
      )}
    </div>
  );
}
