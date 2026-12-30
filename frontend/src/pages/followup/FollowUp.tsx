/** The witness rings back in the browser and asks whether the promise was kept. */
import { useEffect, useState } from 'react';
import { useLocation, useParams } from 'react-router-dom';
import { Button, ButtonLink } from '../../components/Button';
import { Notice } from '../../components/Notice';
import { Page, PageTitle } from '../../components/Page';
import { config } from '../../config';
import { formatDay, formatDue, formatTime } from '../../domain/dates';
import { followUpStep, type StepId } from '../../domain/followUp';
import { SCENARIOS } from '../../domain/scenarios';
import type { PromiseRecord } from '../../domain/types';
import { speaker } from '../../services';
import { startRingtone } from '../../services/ringtone';
import { useWorkspace } from '../../state/workspaceContext';
import { ResultCard, type ResultCardState } from './ResultCard';
import { Icon } from '../../components/ui/Icon';
import styles from './FollowUp.module.css';

export function FollowUp() {
  const { id } = useParams();
  const { key } = useLocation();
  const { promises } = useWorkspace();
  const promise = promises.find((item) => item.id === id);

  if (!promise) {
    return (
      <Page title="Nothing to follow up">
        <Notice
          heading="h1"
          title="Nothing to follow up"
          actions={<ButtonLink to="/promises">See all promises</ButtonLink>}
        >
          This promise was deleted, or it’s more than {config.testDataHours} hours old.
        </Notice>
      </Page>
    );
  }
  // Each visit is a new call, even when this page is already open.
  return <FollowUpCall key={key} promise={promise} />;
}

type Phase = 'ringing' | 'talking' | 'missed';

function FollowUpCall({ promise }: { promise: PromiseRecord }) {
  const { preferences, followUps } = useWorkspace();
  // The call keeps the facts it started with, even after the result is saved.
  const [facts] = useState(promise);
  const [phase, setPhase] = useState<Phase>(promise.status === 'waiting' ? 'ringing' : 'talking');
  const [path, setPath] = useState<StepId[]>(promise.status === 'waiting' ? [] : ['hello']);
  const scenario = SCENARIOS[facts.scenarioId];
  const { ringing, missed } = followUps;
  const { sound } = preferences;

  useEffect(() => {
    if (phase !== 'ringing') return;
    ringing(facts.id);
    const stopRinging = sound ? startRingtone() : () => undefined;
    const giveUp = setTimeout(() => {
      missed(facts.id);
      setPhase('missed');
    }, config.ringSeconds * 1000);
    return () => {
      stopRinging();
      clearTimeout(giveUp);
    };
    // Only the phase starts or stops the ringing.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase]);

  useEffect(() => () => speaker.stop(), []);

  function go(next: StepId) {
    const step = followUpStep(next, facts, scenario);
    setPath((steps) => [...steps, next]);
    setPhase('talking');
    speaker.setEnabled(sound);
    const words = step.lines.find((line) => line.who === 'witness');
    if (words) void speaker.say(words.text, 'witness');

    if (step.result) followUps.recordResult(facts.id, step.result.status, step.result.told);
    if (step.effect === 'again') followUps.putOff(facts.id);
    if (step.effect === 'off') void followUps.stopAll();
  }

  const checkAt = facts.checkAt ? new Date(facts.checkAt) : null;
  const when = checkAt ? `${formatDay(checkAt)}, ${formatTime(checkAt)}` : 'A test follow-up';

  if (phase === 'missed') {
    return (
      <Page title="You missed the witness">
        <Notice
          heading="h1"
          urgent
          tone="witness"
          title="You missed the witness"
          actions={
            <>
              <Button look="dark" onClick={() => setPhase('ringing')}>
                Ring me now
              </Button>
              <ButtonLink look="darkOutline" to="/promises">
                See all promises
              </ButtonLink>
            </>
          }
        >
          It called to check on something for you. The promise is still open.
        </Notice>
      </Page>
    );
  }

  if (phase === 'ringing') {
    return <Ringing when={when} onAnswer={() => go('hello')} onDecline={() => go('later')} />;
  }

  const steps = path.map((step) => followUpStep(step, facts, scenario));
  const last = steps[steps.length - 1]!;
  const lines = steps.flatMap((step) => step.lines);
  const result = steps.findLast((step) => step.result)?.result ?? null;

  let card: ResultCardState = 'hidden';
  if (last.effect === 'off') card = 'off';
  else if (last.effect === 'again') card = 'again';
  else if (result) card = result.status;
  else if (steps.some((step) => step.reveals)) card = 'unchecked';

  return (
    <div className={styles.talk}>
      <PageTitle>Follow-up call</PageTitle>
      <header className={styles.band}>
        <div className={`wrap ${styles.bandRow}`}>
          <div>
            <h1>Follow-up call</h1>
            <p>{when}</p>
          </div>
        </div>
      </header>

      <main id="main" className={`wrap ${styles.columns}`}>
        <div className={styles.conversation}>
          <div role="log" aria-label="Captions" className={styles.log}>
            {lines.map((line, index) => (
              <p key={index} data-who={line.who}>
                <b>{line.who === 'witness' ? 'Witness' : 'You'}</b>
                <span>{line.text}</span>
              </p>
            ))}
          </div>

          {last.choices.length > 0 ? (
            <div className={styles.answers}>
              <h2>Your answer</h2>
              <div className={styles.buttons}>
                {last.choices.map(({ label, to }) => (
                  <Button key={to} look="outline" onClick={() => go(to)}>
                    {label}
                  </Button>
                ))}
              </div>
              {!last.choices.some(({ to }) => to === 'stop') && (
                <Button look="text" className={styles.stop} onClick={() => go('stop')}>
                  “Stop calling me”
                </Button>
              )}
            </div>
          ) : (
            <div className={`${styles.answers} ${styles.buttons}`}>
              {result ? (
                <ButtonLink to={`/promises?show=${facts.id}`}>Review promise details</ButtonLink>
              ) : (
                <ButtonLink to="/promises">Back to promises</ButtonLink>
              )}
              {result && (
                <Button look="outline" onClick={() => setPath(['hello', 'ask'])}>
                  Try a different answer
                </Button>
              )}
            </div>
          )}
        </div>

        <ResultCard
          state={card}
          told={result?.told ?? null}
          heard={`${facts.notes.what}${facts.notes.due ? `, by ${formatDue(facts.notes.due)}` : ''}`}
          reference={facts.notes.reference}
          requirement={facts.notes.need}
        />
      </main>
    </div>
  );
}

function Ringing({ when, onAnswer, onDecline }: { when: string; onAnswer: () => void; onDecline: () => void }) {
  return (
    <main id="main" className={styles.ringing}>
      <PageTitle>Your witness is calling</PageTitle>
      <p className={styles.when}>
        <b>{when}.</b> In this test, one minute after your call.
      </p>
      <div role="alert">
        <h1>Your witness is calling</h1>
        <p className={`mono ${styles.number}`}>{config.numbers.witness}</p>
      </div>
      <div className={styles.bell} aria-hidden="true">
        {Array.from({ length: 96 }, (_, index) => (
          <span
            key={index}
            style={{
              height: `${20 + Math.round(Math.abs(Math.sin(index * 1.73 + 2) * 0.6 + Math.sin(index * 0.61 + 2) * 0.4) * 130)}px`,
              animationDelay: `${(index * 0.012).toFixed(3)}s`,
            }}
          />
        ))}
      </div>
      <div className={styles.pickUp}>
        <div className={styles.buttons}>
          <Button look="dark" className={styles.answer} onClick={onAnswer} autoFocus>
            <Icon name="phone" size={24} />
            Answer
          </Button>
          <Button look="darkOutline" className={styles.answer} onClick={onDecline}>
            <Icon name="phoneOff" size={24} />
            Not now
          </Button>
        </div>
        <p>It won’t say what the call is about until you confirm it’s you.</p>
      </div>
    </main>
  );
}
