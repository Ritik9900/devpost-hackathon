import { NavLink } from 'react-router-dom';
import { useAuth } from '../state/authContext';
import { Button, ButtonLink } from './Button';
import { Logo } from './Logo';
import styles from './Header.module.css';

const PAGES = [
  { to: '/call/new', label: 'Simulator' },
  { to: '/promises', label: 'Promises' },
  { to: '/guide', label: 'Guide' },
  { to: '/under-the-hood', label: 'Under the hood' },
];

export function Header({ onSky = false }: { onSky?: boolean }) {
  const { user, logOut } = useAuth();
  return (
    <header className={onSky ? styles.sky : styles.header}>
      <a className="skipLink" href="#main">
        Skip to the content
      </a>
      <div className={`wrap ${styles.row}`}>
        <Logo />
        <nav aria-label="Main" className={styles.nav}>
          {PAGES.map(({ to, label }) => (
            <NavLink key={to} to={to}>
              {label}
            </NavLink>
          ))}
          {user ? (
            <Button look="text" className={styles.logOut} onClick={() => void logOut()}>
              Log out
            </Button>
          ) : (
            <>
              <NavLink to="/login">Log in</NavLink>
              <ButtonLink look="outline" to="/signup" className={styles.signUp}>
                Sign up
              </ButtonLink>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
