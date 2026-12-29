import { useEffect, useId, useRef, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { isLive } from '../services';
import type { User } from '../services/auth';
import { useAuth } from '../state/authContext';
import { ButtonLink } from './Button';
import { Logo } from './Logo';
import { Icon, type IconName } from './ui/Icon';
import styles from './Header.module.css';

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
}

const VISITOR: NavItem[] = [
  { to: '/#how-it-works', label: 'How it works', icon: 'book' },
  { to: '/under-the-hood', label: 'Technology', icon: 'code' },
];
const MEMBER: NavItem[] = [
  { to: '/promises', label: 'My promises', icon: 'list' },
  { to: '/guide', label: 'Help', icon: 'book' },
];
const BY_PHONE: NavItem = { to: '/by-phone', label: 'Look up a phone call', icon: 'phone' };

export function Header({ onSky = false }: { onSky?: boolean }) {
  const { user } = useAuth();
  const navId = useId();
  // On narrow screens the links fold into a menu, which closes once a link is followed.
  const [open, setOpen] = useState(false);
  const { key: place, pathname, search } = useLocation();
  const [shownFor, setShownFor] = useState(place);
  if (shownFor !== place) {
    setShownFor(place);
    setOpen(false);
  }

  return (
    <header className={onSky ? `${styles.header} ${styles.sky}` : styles.header}>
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
          <div className={styles.links}>
            {(user ? MEMBER : VISITOR).map((item) => (
              <Item key={item.to} {...item} />
            ))}
          </div>
          <div className={styles.account}>
            {user ? (
              <>
                <ButtonLink to="/call/new" size="small" className={styles.action}>
                  <Icon name="phone" size={16} />
                  New call
                </ButtonLink>
                <AccountMenu key={place} user={user} />
              </>
            ) : (
              <>
                <NavLink to="/login" className={styles.link}>
                  Log in
                </NavLink>
                <ButtonLink size="small" look="outline" to={{ pathname: '/', search: pathname === '/' ? search : '', hash: '#demo' }} className={styles.action}>
                  Try demo
                </ButtonLink>
              </>
            )}
          </div>
        </nav>
      </div>
    </header>
  );
}

function Item({ to, label, icon }: NavItem) {
  const { pathname, search } = useLocation();
  const content = (
    <>
      <Icon name={icon} size={18} className={styles.linkIcon} />
      {label}
    </>
  );
  // A link to a section is not a page, so it is never marked as the current one.
  return to.includes('#') ? (
    <Link to={pathname === '/' ? { pathname, search, hash: to.slice(1) } : to} className={styles.link}>
      {content}
    </Link>
  ) : (
    <NavLink to={to} className={styles.link}>
      {content}
    </NavLink>
  );
}

/** Everything about the account, kept apart from the places you visit. */
function AccountMenu({ user }: { user: User }) {
  const { logOut } = useAuth();
  const panelId = useId();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener('pointerdown', outside);
    document.addEventListener('focusin', outside);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('focusin', outside);
      document.removeEventListener('keydown', escape);
    };
  }, [open]);

  return (
    <div ref={root} className={styles.menu}>
      <button
        ref={trigger}
        type="button"
        className={styles.trigger}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen(!open)}
      >
        <span className={styles.initial} aria-hidden="true">
          {user.email.charAt(0).toUpperCase()}
        </span>
        Account
        <Icon name="chevronDown" size={16} className={styles.chevron} />
      </button>
      <div id={panelId} className={styles.panel} hidden={!open}>
        <p className={styles.email}>
          Logged in as
          <b translate="no">{user.email}</b>
        </p>
        <NavLink to="/start" className={styles.panelItem}>
          <Icon name="settings" size={18} />
          Sound and follow-ups
        </NavLink>
        {isLive && (
          <NavLink to={BY_PHONE.to} className={styles.panelItem}>
            <Icon name={BY_PHONE.icon} size={18} />
            {BY_PHONE.label}
          </NavLink>
        )}
        {isLive && user.isAdmin && (
          <NavLink to="/dashboard" className={styles.panelItem}>
            <Icon name="activity" size={18} />
            Admin dashboard
          </NavLink>
        )}
        <button type="button" className={styles.panelItem} onClick={() => void logOut()}>
          <Icon name="logOut" size={18} />
          Log out
        </button>
      </div>
    </div>
  );
}
