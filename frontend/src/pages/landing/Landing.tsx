import { Link, useLocation } from 'react-router-dom';
import { ButtonLink } from '../../components/Button';
import { Header } from '../../components/Header';
import { Footer, PageTitle } from '../../components/Page';
import { isLive } from '../../services';
import { useAuth } from '../../state/authContext';
import { CallDemo } from './CallDemo';
import { selectedStory } from './stories';
import hills from './hills.svg';
import styles from './Landing.module.css';

export function Landing() {
  const { user } = useAuth();
  const { search } = useLocation();
  const story = selectedStory(new URLSearchParams(search).get('story'));
  const destination = `/call/new?story=${isLive && story.scenarioId === 'appointment' ? 'wedding' : story.id}`;
  return (
    <>
      <PageTitle>A promise made. A promise kept?</PageTitle>
      <Header onSky />
      <main id="main">
        <div className={styles.hero}>
          <img src={hills} alt="" width="1440" height="460" />
          <div className={`wrap ${styles.pitch}`}>
            <h1>
              A promise made. <span>A promise kept?</span>
            </h1>
            <p>
              Add an AI witness to your call. It listens quietly, reads back what each side needs to do, then calls
              you to check what happened.
            </p>
            <ButtonLink to={{ pathname: '/', search, hash: '#demo' }}>Try the demo</ButtonLink>
            <small>Four stories. No account or microphone needed.</small>
          </div>
        </div>

        <CallDemo />

        <div className={`wrap ${styles.info}`}>
          <section id="how-it-works">
            <h2>How it works</h2>
            <ol className={styles.steps}>
              <li>
                <h3>Merge the call</h3>
                <p>Ask everyone first. In the demo, the witness introduces itself as soon as you add it.</p>
              </li>
              <li>
                <h3>Check the details</h3>
                <p>Review promises and deadlines privately after the call.</p>
              </li>
              <li>
                <h3>Get a follow-up</h3>
                <p>Opt in to a callback. If something’s missing, get the facts for your next call.</p>
              </li>
            </ol>
            <p className={styles.test}>
              <Link to={user ? destination : '/signup'} state={user ? undefined : { from: destination }}>Start a test call</Link>
              {!user && ' with a free account.'}
            </p>
          </section>
          <section id="privacy" className={styles.privacy}>
            <h2>Privacy</h2>
            <div>
              <details>
                <summary>What does this demo collect?</summary>
                <p>
                  All four stories are fictional. Your replies stay on this page. The demo doesn’t use your microphone,
                  save notes or call anyone.
                </p>
              </details>
              <details>
                <summary>What does the witness keep on a test call?</summary>
                <p>
                  It starts taking notes after its introduction. It keeps promises, not audio or captions.
                </p>
              </details>
              <details>
                <summary>What happens if someone objects?</summary>
                <p>The witness deletes the notes from that call and leaves.</p>
              </details>
              <details>
                <summary>Can I stop follow-up calls?</summary>
                <p>Yes. Say “stop calling me” on a follow-up. <Link to="/guide#privacy">More about privacy</Link></p>
              </details>
            </div>
          </section>
        </div>
      </main>
      <Footer />
    </>
  );
}
