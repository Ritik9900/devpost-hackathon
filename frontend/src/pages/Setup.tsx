/** Choose who to call and how the representative behaves, then see the three numbers. */
import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Button } from '../components/Button';
import { ChoiceCard } from '../components/ChoiceCard';
import { Notice } from '../components/Notice';
import { Page } from '../components/Page';
import { config } from '../config';
import { SCENARIO_LIST, SCENARIOS, TWISTS } from '../domain/scenarios';
import type { ScenarioId, Twist } from '../domain/types';
import { isLive, isPreview } from '../services';
import type { CallMode } from '../services/calls';
import { useWorkspace } from '../state/workspaceContext';
import styles from './Setup.module.css';

const COUNT_WORDS = ['no', 'one', 'two', 'three', 'four', 'five'];

export function Setup() {
  const { preferences, promises, callsLeft, startCall } = useWorkspace();
  const navigate = useNavigate();
  const [query] = useSearchParams();
  const earlier = promises.find((promise) => promise.id === query.get('about')) ?? null;

  const [scenarioId, setScenarioId] = useState<ScenarioId>(earlier?.scenarioId ?? 'refund');
  const [twist, setTwist] = useState<Twist>('wrong-reference');
  const [mode, setMode] = useState<CallMode>('you');
  const [pausedSeen, setPausedSeen] = useState(false);

  const scenario = SCENARIOS[scenarioId];
  // Choosing another company starts a fresh call instead of chasing the old promise.
  const previous = earlier?.scenarioId === scenarioId ? earlier : null;
  const goal = previous
    ? `chase what you were promised. Your ${scenario.referenceName} is ${previous.notes.reference}.`
    : scenario.goal;

  function start(sample: boolean) {
    const id = startCall({ scenario, twist, previous, sample, ...(isLive && !sample ? { mode } : {}) });
    if (id) void navigate(`/call/${id}`);
  }

  return (
    <Page title="Set up your test call">
      <h1 className={styles.title}>Set up your test call</h1>

      {!config.callbacksEnabled && !pausedSeen && (
        <div className={styles.notice}>
          <Notice
            title="Follow-up calls are paused"
            actions={
              <Button look="dark" onClick={() => setPausedSeen(true)}>
                Continue anyway
              </Button>
            }
          >
            You can still make a test call and read the notes. The witness won’t ring you back for now.
          </Notice>
        </div>
      )}

      <div className={styles.columns}>
        <div className={styles.choices}>
          <fieldset>
            <legend>Who are you calling?</legend>
            <div className={styles.list}>
              {SCENARIO_LIST.map(({ id, company, situation }) => (
                <ChoiceCard
                  key={id}
                  look="row"
                  name="scenario"
                  title={company}
                  checked={id === scenarioId}
                  onChoose={() => setScenarioId(id)}
                >
                  {situation}
                </ChoiceCard>
              ))}
            </div>
          </fieldset>

          {isLive && (
            <fieldset>
              <legend>Who speaks for you?</legend>
              <div className={styles.grid}>
                <ChoiceCard look="small" name="mode" title="You" checked={mode === 'you'} onChoose={() => setMode('you')}>
                  Talk through this browser’s microphone.
                </ChoiceCard>
                <ChoiceCard
                  look="small"
                  name="mode"
                  title="A simulated caller"
                  checked={mode === 'ai'}
                  onChoose={() => setMode('ai')}
                >
                  A Gemini voice makes the call. You listen and read along.
                </ChoiceCard>
              </div>
            </fieldset>
          )}

          <fieldset>
            <legend>What should the representative do?</legend>
            <div className={styles.grid}>
              {TWISTS.map(({ id, name, tests }) => (
                <ChoiceCard
                  key={id}
                  look="small"
                  name="twist"
                  title={name}
                  checked={id === twist}
                  onChoose={() => setTwist(id)}
                >
                  {tests}
                </ChoiceCard>
              ))}
            </div>
          </fieldset>
        </div>

        <section aria-labelledby="lines" className={styles.lines}>
          <h2 id="lines">The three lines</h2>
          <p className={styles.quiet}>
            {isPreview ? 'Twilio will join these into one call. This preview dials nobody.' : 'Twilio joins these into one call.'}
          </p>
          <dl>
            <div>
              <dt className={styles.from}>From</dt>
              <dd className={styles.who}>{isLive && mode === 'ai' ? 'Simulated caller' : 'You'}</dd>
              <dd className={styles.number}>{config.numbers.from}</dd>
              <dd className={styles.quiet}>
                {isLive && mode === 'ai' ? 'A Gemini voice speaks for you' : 'Speaks through this browser'}
              </dd>
            </div>
            <div>
              <dt>To</dt>
              <dd className={styles.who}>{scenario.company}</dd>
              <dd className={styles.number}>{config.numbers.to}</dd>
              <dd className={styles.quiet}>
                {isLive ? 'A Gemini voice plays the representative. ' : 'Simulated representative. '}No real company is
                called.
              </dd>
            </div>
            <div>
              <dt className={styles.witness}>Witness</dt>
              <dd className={styles.who}>AI witness</dd>
              <dd className={styles.number}>{config.numbers.witness}</dd>
              <dd className={styles.quiet}>Joins when you add it, once the company agrees</dd>
            </div>
          </dl>

          <p className={styles.goal}>
            <b>Your goal:</b> {goal}
          </p>

          {callsLeft > 0 ? (
            <>
              <Button look="witness" wide className={styles.start} onClick={() => start(false)}>
                <PhoneIcon />
                Start the call
              </Button>
              <p className={styles.limit}>
                You have {COUNT_WORDS[callsLeft] ?? callsLeft} test {callsLeft === 1 ? 'call' : 'calls'} left today.
              </p>
            </>
          ) : (
            <Notice
              tone="problem"
              title="You’ve used today’s five test calls"
              actions={
                <Button look="dark" onClick={() => start(true)}>
                  Open the sample call
                </Button>
              }
            >
              The limit keeps the service free for everyone. You can still walk through a sample call today.
            </Notice>
          )}
          <p className={styles.limit}>
            {preferences.followUps ? 'The witness will ring you back.' : 'Follow-up calls are off.'}{' '}
            <Link to="/start">Change sound or follow-ups</Link>
          </p>
        </section>
      </div>
    </Page>
  );
}

function PhoneIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" className={styles.phone} aria-hidden="true">
      <path d="M5 3h4l2 5-2.5 1.8a12 12 0 0 0 5.7 5.7L16 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 5a2 2 0 0 1 2-2z" />
    </svg>
  );
}
