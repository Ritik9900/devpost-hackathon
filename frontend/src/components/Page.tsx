/** The frame shared by the ordinary pages: title, header, content and footer. */
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { config } from '../config';
import { isLive } from '../services';
import { Header } from './Header';
import styles from './Page.module.css';

export function PageTitle({ children }: { children: string }) {
  return <title>{`${children} | ${config.appName}`}</title>;
}

export function Footer() {
  return (
    <footer className={styles.footer}>
      <div className={`wrap ${styles.footerRow}`}>
        <p>Twilio Voice AI Hackathon</p>
        <nav aria-label="Footer">
          <Link to="/guide">User guide</Link>
          <Link to="/under-the-hood">Technology</Link>
          <Link to="/#privacy">Privacy</Link>
          {isLive && <Link to="/by-phone">Phone lookup</Link>}
          <a href={config.repositoryUrl}>Code on GitHub</a>
        </nav>
      </div>
    </footer>
  );
}

export function Page({ title, children }: { title: string; children: ReactNode }) {
  return (
    <>
      <PageTitle>{title}</PageTitle>
      <Header />
      <main id="main" className={`wrap ${styles.main}`}>
        {children}
      </main>
      <Footer />
    </>
  );
}
