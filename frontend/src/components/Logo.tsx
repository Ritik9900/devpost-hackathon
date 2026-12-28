import { Link } from 'react-router-dom';
import { config } from '../config';
import styles from './Logo.module.css';

export function Logo() {
  return (
    <Link to="/" className={styles.logo}>
      <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
        <path d="M4 14v4m6-9v14m6-19v24m6-18v12m6-8v4" />
      </svg>
      {config.appName}
    </Link>
  );
}
