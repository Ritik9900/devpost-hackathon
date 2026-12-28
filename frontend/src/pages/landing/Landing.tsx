import { Link } from 'react-router-dom';
import { ButtonLink } from '../../components/Button';
import { Header } from '../../components/Header';
import { Footer, PageTitle } from '../../components/Page';
import { config } from '../../config';
import { useAuth } from '../../state/authContext';
import { CallStory } from './CallStory';
import styles from './Landing.module.css';

const STEPS = [
  {
    title: '1. Call a company',
    text: 'Pick a situation. A simulated representative answers, and you can speak or tap your replies.',
  },
  {
    title: '2. Bring in the witness',
    text: 'It introduces itself, then goes quiet. Ask what it heard and correct any detail while everyone is still there.',
  },
  {
    title: '3. Answer the follow-up',
    text: 'A minute later it rings you in the browser to ask whether the promise was kept.',
  },
];

const NUMBERS = [
  { name: 'From', number: config.numbers.from, who: 'You, speaking from this browser' },
  { name: 'To', number: config.numbers.to, who: 'The company, played by a second voice' },
  { name: 'Witness', number: config.numbers.witness, who: 'The AI, silent until someone asks' },
];

const MANNERS = [
  { title: 'It announces itself', text: 'Nothing said before the introduction is noted.' },
  { title: 'It leaves when asked', text: 'If anyone objects, it deletes its notes and hangs up.' },
  { title: 'It keeps promises, not audio', text: 'Captions disappear when the call ends.' },
  { title: 'It never speaks for you', text: 'No negotiating, no advice, no agreeing to anything.' },
];

export function Landing() {
  const { user } = useAuth();
  return (
    <>
      <PageTitle>A promise made. A promise kept?</PageTitle>
      <Header onSky />
      <main id="main">
        <div className={styles.hero}>
          <div className={`wrap ${styles.pitch}`}>
            <h1>
              A promise made. <span>A promise kept?</span>
            </h1>
            <div className={styles.offer}>
              <p>
                Add an AI witness to your phone call. It listens quietly, reads back what was promised, then calls you
                to check what actually happened.
              </p>
              <div className={styles.actions}>
                <ButtonLink to={user ? '/call/new' : '/signup'}>Start a test call</ButtonLink>
                <Link to="/guide">Read the guide</Link>
              </div>
              <small>Runs in your browser. No phone needed.</small>
            </div>
          </div>
        </div>

        <CallStory />

        <section className={`wrap ${styles.section}`}>
          <h2>Try the whole thing in about three minutes</h2>
          <ol className={styles.steps}>
            {STEPS.map(({ title, text }) => (
              <li key={title}>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className={`wrap ${styles.section} ${styles.sides}`}>
          <div className={styles.lead}>
            <h2>Three numbers, one call</h2>
            <p>The simulator joins three Twilio numbers. You can see which one is speaking at every moment.</p>
          </div>
          <dl className={styles.numbers}>
            {NUMBERS.map(({ name, number, who }) => (
              <div key={name}>
                <dt>
                  <span>{name}</span>
                </dt>
                <dd className="mono">{number}</dd>
                <dd>{who}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className={`wrap ${styles.section} ${styles.sides}`}>
          <div className={styles.lead}>
            <h2>A witness with manners</h2>
          </div>
          <ul className={styles.manners}>
            {MANNERS.map(({ title, text }) => (
              <li key={title}>
                <b>{title}</b>
                {text}
              </li>
            ))}
          </ul>
        </section>
      </main>
      <Footer />
    </>
  );
}
