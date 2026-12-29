import { useId, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { isLive } from '../services';
import { useAuth } from '../state/authContext';
import { Button, ButtonLink } from './Button';
import { Logo } from './Logo';
import { Icon } from './ui/Icon';
import styles from './Header.module.css';

const PAGES = [
  { to: '/call/new', label: 'Simulator' },
  { to: '/promises', label: 'Promises' },
  { to: '/guide', label: 'Guide' },
  { to: '/under-the-hood', label: 'Under the hood' },
];

export function Header({ onSky = false }: { onSky?: boolean }) {
  const { user, logOut } = useAuth();
  const navId = useId();
  // On narrow screens the links fold into a menu, which closes once a link is followed.
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const [shownFor, setShownFor] = useState(pathname);
  if (shownFor !== pathname) {
    setShownFor(pathname);
    setOpen(false);
  }

  return (
    <header className={onSky ? styles.sky : styles.header}>
      <a className="skipLink" href="#main">
        Skip to the content
      </a>
      <div className={`wrap ${styles.row}`}>
        <Logo />
        <button
          type="button"
          className={styles.menuButton}
          aria-expanded={open}
          aria-controls={navId}
          onClick={() => setOpen((shown) => !shown)}
        >
          <Icon name={open ? 'close' : 'menu'} size={20} />
          Menu
        </button>
        <nav id={navId} aria-label="Main" className={styles.nav} data-open={open}>
          {PAGES.map(({ to, label }) => (
            <NavLink key={to} to={to}>
              {label}
            </NavLink>
          ))}
          {isLive && <NavLink to="/by-phone">By phone</NavLink>}
          {isLive && user?.isAdmin && <NavLink to="/dashboard">Dashboard</NavLink>}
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
