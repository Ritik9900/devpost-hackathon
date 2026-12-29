/**
 * The witness really calls this browser back. Answer, then speak or tap an answer. The witness
 * gives no details until you confirm it is you, exactly as on a phone.
 */
import type { Call } from '@twilio/voice-sdk';
import { useEffect, useRef, useState } from 'react';
import { Button, ButtonLink } from '../../components/Button';
import { Page } from '../../components/Page';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { EmptyState } from '../../components/ui/EmptyState';
import { Icon } from '../../components/ui/Icon';
import { SCENARIOS } from '../../domain/scenarios';
import type { Party } from '../../domain/types';
import { listen } from '../../services/api';
import { ringingCall } from '../../services/incoming';
import { startRingtone } from '../../services/ringtone';
import { answerFollowUp, fetchActiveFollowUp, type ActiveFollowUp } from '../../services/serverData';
import { useWorkspace } from '../../state/workspaceContext';
import styles from './LiveFollowUp.module.css';

type Phase = 'ringing' | 'connecting' | 'talking' | 'ended' | 'none';

interface Line {
  id: number;
  who: Party | null;
  text: string;
}

const GENERIC_ANSWERS = ['Yes, go ahead.', 'Not now.', 'Yes, slowly.', 'No, thanks.'];
const NAMES: Record<Party, string> = { you: 'You', company: 'Company', witness: 'Witness' };

function useCallTimer(running: boolean): string {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setSeconds((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, [running]);
  return `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
}

export function LiveFollowUp() {
  const { preferences, refresh } = useWorkspace();
  const [call] = useState<Call | null>(() => ringingCall());
  const [phase, setPhase] = useState<Phase>(call ? 'ringing' : 'none');
  const [session, setSession] = useState<ActiveFollowUp | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [muted, setMuted] = useState(false);
  const count = useRef(0);
  const log = useRef<HTMLDivElement>(null);
  const elapsed = useCallTimer(phase === 'talking');

  useEffect(() => {
    if (!call) return;
    const end = () => setPhase('ended');
    call.on('disconnect', end);
    call.on('cancel', end);
    return () => {
      call.off('disconnect', end);
      call.off('cancel', end);
    };
  }, [call]);

  useEffect(() => {
    if (phase !== 'ringing' || !preferences.sound) return;
    return startRingtone();
  }, [phase, preferences.sound]);

  useEffect(() => {
    if (phase === 'ended') refresh(); // the result is saved on the server
  }, [phase, refresh]);

  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [lines]);

  // Once answered, find the witness's session and show what it says.
  useEffect(() => {
    if (phase !== 'connecting') return;
    let stop: (() => void) | null = null;
    let cancelled = false;
    void (async () => {
      for (let attempt = 0; attempt < 10 && !cancelled; attempt += 1) {
        const found = await fetchActiveFollowUp().catch(() => null);
        if (found) {
          setSession(found);
          setPhase('talking');
          stop = listen(`/followups/${found.sessionId}/events`, (event) => {
            if (event.type === 'caption') {
              count.current += 1;
              const who: Party | null = event.who === 'you' || event.who === 'witness' ? event.who : null;
              const line: Line = { id: count.current, who, text: String(event.text ?? '') };
              setLines((all) => [...all, line]);
            }
            if (event.type === 'ended') setPhase('ended');
          });
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, 500));
      }
      if (!cancelled) setPhase('talking');
    })();
    return () => {
      cancelled = true;
      stop?.();
    };
  }, [phase]);

  if (phase === 'none') {
    return (
      <Page title="No call">
        <div className={styles.narrow}>
          <Card>
            <EmptyState
              icon="phone"
              title="Nobody is calling right now"
              action={<ButtonLink to="/promises">See your promises</ButtonLink>}
            >
              The witness rings this page when a promise is due. Keep a tab open to answer, or ask it to call
              you now from your promises.
            </EmptyState>
          </Card>
        </div>
      </Page>
    );
  }

  const scenario = session?.scenarioId ? SCENARIOS[session.scenarioId] : null;
  const answers = [...(scenario ? Object.values(scenario.answers).map((answer) => answer.said) : []), ...GENERIC_ANSWERS];
  const status = {
    ringing: {
      text: 'Incoming call',
      badge: (
        <Badge tone="witness" dot pulse>
          Ringing
        </Badge>
      ),
    },
    connecting: { text: 'Connecting…', badge: <Badge tone="info">Connecting</Badge> },
    talking: {
      text: `On the call · ${elapsed}`,
      badge: (
        <Badge tone="success" dot pulse>
          Live
        </Badge>
      ),
    },
    ended: { text: 'Call ended', badge: <Badge tone="neutral">Ended</Badge> },
  }[phase];

  return (
    <Page title="The witness is calling">
      <div className={styles.layout}>
        <section className={styles.caller} aria-label="Call">
          <div className={phase === 'ringing' ? `${styles.avatar} ${styles.ringing}` : styles.avatar}>
            <Icon name="phone" size={34} />
          </div>
          <h1 className={styles.name}>AI call witness</h1>
          <p className={styles.status}>{status.text}</p>
          {status.badge}
          {scenario && <p className={styles.about}>About your call to {scenario.company.toLowerCase()}</p>}

          {phase === 'ringing' && call && (
            <div className={styles.ringActions}>
              <button
                type="button"
                className={`${styles.round} ${styles.decline}`}
                onClick={() => {
                  call.reject();
                  setPhase('ended');
                }}
              >
                <Icon name="phoneOff" size={26} />
                <span>Decline</span>
              </button>
              <button
                type="button"
                className={`${styles.round} ${styles.answer}`}
                onClick={() => {
                  call.accept();
                  setPhase('connecting');
                }}
              >
                <Icon name="phone" size={26} />
                <span>Answer</span>
              </button>
            </div>
          )}

          {(phase === 'talking' || phase === 'connecting') && call && (
            <div className={styles.callActions}>
              <Button
                look="darkOutline"
                size="small"
                aria-pressed={muted}
                onClick={() => {
                  call.mute(!muted);
                  setMuted(!muted);
                }}
              >
                <Icon name={muted ? 'micOff' : 'mic'} size={16} />
                {muted ? 'Unmute' : 'Mute'}
              </Button>
              <Button look="danger" size="small" onClick={() => call.disconnect()}>
                <Icon name="phoneOff" size={16} />
                Hang up
              </Button>
            </div>
          )}

          {phase === 'ended' && (
            <div className={styles.callActions}>
              <ButtonLink to="/promises" size="small">
                See your promises
              </ButtonLink>
            </div>
          )}

          <p className={styles.privacy}>
            <Icon name="lock" size={14} /> Nothing is recorded. The witness shares details only after you confirm it’s
            you.
          </p>
        </section>

        <div className={styles.side}>
          <Card title="Captions" description="Gone when the call ends" padding="flush">
            <div ref={log} className={styles.log} role="log" aria-live="polite" tabIndex={0}>
              {lines.length === 0 ? (
                <p className={styles.waiting}>
                  {phase === 'ringing'
                    ? 'Answer to hear the witness.'
                    : phase === 'ended'
                      ? 'The captions are gone.'
                      : 'Listening…'}
                </p>
              ) : (
                lines.map((line) => (
                  <p key={line.id} className={styles.line} data-who={line.who ?? 'event'}>
                    <b>{line.who ? NAMES[line.who] : ''}</b>
                    <span>{line.text}</span>
                  </p>
                ))
              )}
            </div>
          </Card>

          <Card title="Tap to answer" description="Or just speak. A tapped answer counts as what you said.">
            <div className={styles.answers}>
              {answers.map((text) => (
                <button
                  key={text}
                  type="button"
                  className={styles.chip}
                  disabled={!session || phase !== 'talking'}
                  onClick={() => session && void answerFollowUp(session.sessionId, text).catch(() => undefined)}
                >
                  {text}
                </button>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </Page>
  );
}
